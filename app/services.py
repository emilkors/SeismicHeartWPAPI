# app/services.py
from LoadingModule import Recording
import numpy as np
from typing import List, Dict
import zlib

from typing import List, Dict
from LoadingModule import Recording
import numpy as np
import pandas as pd

INIT_ALGORITHM_VERSION = "0.0.1"
SEGM_ALGORITHM_VERSION = "0.0.1"

def process_subject_recordings(rec_inputs: List):
    """
    Service to process all recordings for a subject.
    Returns a dictionary of results keyed by MessageId.
    """
    results_per_recording = {}

    for rec_input in rec_inputs:
        # Handle upstream failed recordings
        if rec_input.Body == "ProcessErrorOccurred":
            init_results = {
                "TimeOfRecording": rec_input.TimeOfRecording,
                "accelerometer_position": None,
                "accelerometer_sqi": None,
                "algorithm_version": INIT_ALGORITHM_VERSION
            }
            fiducials_per_channel = {ch_set['value']: [] for ch_set in rec_input.ChannelSettings}
        else:
            # Instantiate Recording
            rec = Recording.from_json(rec_input.ChannelSettings, rec_input.Fs, rec_input.MessageId)
            
            # Lifecycle
            rec.SetTimeStamp(rec_input.TimeOfRecording)
            rec.SetSQIAndAccDerivedPosition(rec_input.Body)
            rec.SetSignalHandlers(data_matrix=rec_input.Body, segment_SCG=1, segment_ECG=1, get_maps=0)

            # Initialization results
            init_results = {
                "TimeOfRecording": rec.GetTimeStamp(),
                "accelerometer_position": rec.GetAccelerometerDerivedPosition(),
                "accelerometer_sqi": rec.GetAccelerometerSQI(),
                "algorithm_version": INIT_ALGORITHM_VERSION
            }

            # Fiducials per channel
            fiducials_per_channel = {}
            for ch_set in rec.ChannelSettings:
                idx = ch_set["channel_nr"]
                ch_id = ch_set["value"]
                if rec.SignalHandler[idx] is not None and rec.SignalHandler[idx].FiducialHandler is not None:
                    time = rec.SignalHandler[idx].FiducialHandler.GetBeatsFiducialsTime()
                    amp = rec.SignalHandler[idx].FiducialHandler.GetBeatsFiducialsAmplitude().add_suffix("_amp")
                    if time.shape[0] > 1:
                        combined = pd.concat([time,amp],axis=1)
                        fiducials_per_channel[ch_id] = combined.to_dict(orient="list")
                    else:
                        fiducials_per_channel[ch_id] = []
                else:
                    fiducials_per_channel[ch_id] = []

        fiducials_per_channel['algo_version'] = SEGM_ALGORITHM_VERSION        
        # Combine results for this recording
        results_per_recording[rec_input.MessageId] = {
            "init_results": init_results,
            "fiducials": fiducials_per_channel
        }

    return results_per_recording
import io
import base64
import zlib
import numpy as np

MAX_BEATS = None  # set an int to limit beats per channel, e.g., 10
FULL_DOWNSAMPLE = 12
SEGMENTED_DOWNSAMPLE = 5
def encode_array(arr: np.ndarray) -> str:
    """
    Encode NumPy array to base64 string with zlib compression for efficient JSON transport.
    """
    arr = np.asarray(arr, dtype=np.float32)  # force float32 to save space
    buf = io.BytesIO()
    np.save(buf, arr, allow_pickle=False)
    compressed = zlib.compress(buf.getvalue(), level=6)
    return base64.b64encode(compressed).decode("ascii")
def safe_encode_array(arr: np.ndarray) -> str:
    arr = np.nan_to_num(arr, nan=0.0, posinf=1e10, neginf=-1e10)
    return encode_array(arr)

def run_complete_segmentation(rec_input):
    """
    Compute heavy algorithm for ALL channels of a recording.
    Returns compact, base64-encoded arrays with shared time axes and ch_id preserved.
    """
    if rec_input.Body == "ProcessErrorOccurred":
        return
    
    rec = Recording.from_json(rec_input.ChannelSettings, rec_input.Fs, rec_input.MessageId)
    rec.SetSignalHandlers(data_matrix=rec_input.Body, segment_SCG=1, segment_ECG=1, get_maps=0)
    
    rec_data = {
        "time_axes": {"full": None, "segmented": None},
        "full_signal": {},
        "all_signals": {"normal": {}, "s2warp": {}},
        "mean": {"normal": {}, "s2warp": {}},
        "median": {"normal": {}, "s2warp": {}},
        "fiducial_points": {"full":{},"mean":{}}
    }

    # ---------- Full signals ----------
    for ch_set in rec.ChannelSettings:
        idx = ch_set["channel_nr"]
        ch_id = ch_set["value"]

        if ch_set["noiseReductionPre"] == "SCG":
            full_signal = rec.SignalHandler[idx].GetBandpassFilteredData(
                rec.SamplingFreq, 60, 1, order_lp=3, order_hp=3
            )
        elif ch_set["noiseReductionPre"] == "ECG":
            full_signal = rec.SignalHandler[idx].GetECGPreprocessedData(int(rec.SamplingFreq))
        else:
            full_signal = rec.SignalHandler[idx].GetData()

        time_vec = rec.SignalHandler[idx].GetTimeVector()
        
        full_signal_ds = full_signal[::FULL_DOWNSAMPLE]
        time_vec_ds = time_vec[::FULL_DOWNSAMPLE]
        

        if rec_data["time_axes"]["full"] is None:
            rec_data["time_axes"]["full"] = safe_encode_array(np.asarray(time_vec_ds))

        rec_data["full_signal"][ch_id] = {
            "signal": safe_encode_array(full_signal_ds),
            "time_ref": "full"
        }

        if rec.SignalHandler[idx].FiducialHandler is not None:
            if ch_set["noiseReductionPre"] == "SCG":
                ref = 'Fs'
            elif ch_set["noiseReductionPre"] == "ECG":
                ref = 'R_peaks'
                
            fiducials = (rec.SignalHandler[idx].FiducialHandler.GetAllFiducialsSignal() / int(rec.SamplingFreq))
            if fiducials.shape[0] != 0:
                fiducials = fiducials.to_dict(orient="list")
                fiducials_mn = (
                    rec.SignalHandler[idx]
                    .FiducialHandler
                    .GetAllFiducialsSignalMean(ref) / int(rec.SamplingFreq)
                ).to_dict()
            else:
                fiducials = []
                fiducials_mn = []
        else:
            fiducials = []
            fiducials_mn = []
        rec_data["fiducial_points"]["full"][ch_id] = fiducials
        rec_data["fiducial_points"]["mean"][ch_id] = fiducials_mn

    # ---------- Segmentation ----------
    segmentations = {idx: rec.SignalHandler[idx].GetSegmentationInfo()
                     for idx, _ in enumerate(rec.ChannelSettings)}

    for seg_idx, seg_ch_set in enumerate(rec.ChannelSettings):
        S1_locs, S2_locs = segmentations[seg_idx]
        if S1_locs is None:
            continue

        seg_ch_id = seg_ch_set["value"]  # channel used to compute segmentation

        for inner_ch_set in rec.ChannelSettings:
            inner_idx = inner_ch_set["channel_nr"]
            inner_ch_id = inner_ch_set["value"]

            bts, time_bts = rec.SignalHandler[inner_idx].GetSegmentedBeats(
                S1_locs, inner_ch_set["noiseReductionPre"]
            )
            if bts is None:
                continue
            
            bts_ds = bts[::SEGMENTED_DOWNSAMPLE,:]
            time_bts_ds = time_bts[::SEGMENTED_DOWNSAMPLE]
            
            # optional: limit number of beats
            if MAX_BEATS is not None:
                bts_ds = bts_ds[:MAX_BEATS]
                time_bts_ds = time_bts_ds[:MAX_BEATS]

            #bts_array = np.asarray(bts_ds, dtype=np.float32)
            #time_bts_array = np.asarray(time_bts_ds, dtype=np.float32)

            if rec_data["time_axes"]["segmented"] is None:
                rec_data["time_axes"]["segmented"] = safe_encode_array(time_bts_ds)

            # initialize keys
            for key in ("normal", "s2warp"):
                rec_data["all_signals"][key].setdefault(inner_ch_id, [])
                rec_data["mean"][key].setdefault(inner_ch_id, [])
                rec_data["median"][key].setdefault(inner_ch_id, [])

            # ---------- Normal beats ----------
            rec_data["all_signals"]["normal"][inner_ch_id].append({
                "ch_id": seg_ch_id,   # preserve segmentation source
                "signal": safe_encode_array(bts_ds),
                "time_ref": "segmented"
            })
            rec_data["mean"]["normal"][inner_ch_id].append({
                "ch_id": seg_ch_id,
                "signal": safe_encode_array(np.mean(bts_ds, axis=1)),
                "time_ref": "segmented"
            })
            rec_data["median"]["normal"][inner_ch_id].append({
                "ch_id": seg_ch_id,
                "signal": safe_encode_array(np.median(bts_ds, axis=1)),
                "time_ref": "segmented"
            })

            # ---------- S2 warped ----------
            if S2_locs is not None:
                warp_bts, _ = rec.SignalHandler[inner_idx].GetSegmentedWarpedBeats(
                    S1_locs, S2_locs, inner_ch_set["noiseReductionPre"]
                )
                warp_bts_array = np.asarray(warp_bts, dtype=np.float32) if warp_bts is not None else bts_ds
                warp_bts_ds = warp_bts_array[:, ::SEGMENTED_DOWNSAMPLE]
                rec_data["all_signals"]["s2warp"][inner_ch_id].append({
                    "ch_id": seg_ch_id,
                    "signal": safe_encode_array(warp_bts_ds),
                    "time_ref": "segmented"
                })
                rec_data["mean"]["s2warp"][inner_ch_id].append({
                    "ch_id": seg_ch_id,
                    "signal": safe_encode_array(np.mean(warp_bts_ds, axis=1)),
                    "time_ref": "segmented"
                })
                rec_data["median"]["s2warp"][inner_ch_id].append({
                    "ch_id": seg_ch_id,
                    "signal": safe_encode_array(np.median(warp_bts_ds, axis=1)),
                    "time_ref": "segmented"
                })

    return rec_data


def initialize_subject(subject_request):
    results_per_recording = {}

    for rec_input in subject_request.recordings:
        if rec_input.Body == "ProcessErrorOccurred":
            init_results = {
                "TimeOfRecording": rec_input.TimeOfRecording,
                "accelerometer_position": None,
                "accelerometer_sqi": None,
            }
            
        else:
            rec = Recording(
                identifier=rec_input.MessageId,
                data_matrix=rec_input.Body,
                channel_settings=rec_input.ChannelSettings,
                sampling_freq=rec_input.Fs,
            )
    
            # lifecycle
            rec.SetTimeStamp(rec_input.TimeOfRecording)
            rec.SetSQIAndAccDerivedPosition(rec_input.Body)
    
            init_results = {
                "TimeOfRecording": rec.GetTimeStamp(),
                "accelerometer_position": rec.GetAccelerometerDerivedPosition(),
                "accelerometer_sqi": rec.GetAccelerometerSQI(),
            }
        results_per_recording[rec_input.MessageId] = init_results
    
    return results_per_recording

def run_fiducials(subject_id: str, rec_inputs: List):
    results_per_recording = {}
    for rec_input in rec_inputs:
        if rec_input.Body == "ProcessErrorOccurred":
            fiducials_per_channel = {}
            for ch_set in rec_input.ChannelSettings:
                ch_id = ch_set['value']
                fiducials_per_channel[ch_id] = []
        else:
            rec = Recording(
                identifier=rec_input.MessageId,
                data_matrix=rec_input.Body,
                channel_settings=rec_input.ChannelSettings,
                sampling_freq=rec_input.Fs,
            )
            rec.SetSignalHandlers(1,1,0,rec_input.Body)
            
            # Extract fiducials per channel
            fiducials_per_channel = {}
            for ch_set in rec.ChannelSettings:
                idx = ch_set["channel_nr"]
                ch_id = ch_set["value"]
                
                if rec.SignalHandler[idx] is not None: 
                    if rec.SignalHandler[idx].FiducialHandler is not None:
                        # Get as dictionary of lists, normalized to seconds
                        fiducials_per_channel[ch_id] = (
                            rec.SignalHandler[idx].FiducialHandler
                            .GetAllFiducialsSignal() / int(rec.SamplingFreq)
                        ).to_dict(orient="list")
                    else:
                        fiducials_per_channel[ch_id] = []
                else:
                    fiducials_per_channel[ch_id] = []
        results_per_recording[rec_input.MessageId] = fiducials_per_channel
    
    return results_per_recording




def run_complete_segmentation_old(subject_id: str, rec_input):
    """
    Compute heavy algorithm for ALL channels of a recording.
    Stores results in cache.
    """
    if rec_input.Body == "ProcessErrorOccurred":
        return
    # Reconstruct Recording object (from database or other source)
    rec = Recording(
        identifier=rec_input.MessageId,
        data_matrix=rec_input.Body,
        channel_settings=rec_input.ChannelSettings,
        sampling_freq=rec_input.Fs,
    )
    rec.SetSignalHandlers(1,1,0,rec_input.Body)

    rec_data = {
        "full_signal": {},
        "all_signals": {"normal": {}, "s2warp": {}},
        "mean": {"normal": {}, "s2warp": {}},
        "median": {"normal": {}, "s2warp": {}},
        "fiducial_points": {},
        "mean_fiducials": {"normal": {}, "s2warp": {}}
    }

    for ch_set in rec.ChannelSettings:
        idx = ch_set["channel_nr"]
        ch_id = ch_set["value"]

        # --- Full signal ---
        if ch_set['noiseReductionPre'] == 'SCG':
            full_signal = rec.SignalHandler[idx].GetBandpassFilteredData(rec.SamplingFreq, 60, 1, order_lp=3, order_hp=3)
        elif ch_set['noiseReductionPre'] == 'ECG':
            full_signal = rec.SignalHandler[idx].GetECGPreprocessedData(int(rec.SamplingFreq))
        else:
            full_signal = rec.SignalHandler[idx].GetData()

        time_vec = rec.SignalHandler[idx].GetTimeVector()
        if rec.SignalHandler[idx].FiducialHandler is not None:
            fiducials = (rec.SignalHandler[idx].FiducialHandler.GetAllFiducialsSignal() / int(rec.SamplingFreq)).to_dict(orient='list')
        else:
            fiducials = []
        
        
        rec_data["full_signal"][ch_id] = {"signal": list(full_signal), "time": list(time_vec)}
        rec_data["fiducial_points"][ch_id] = fiducials

        # --- Segmentation based signals ---
        S1_locs, S2_locs = rec.SignalHandler[idx].GetSegmentationInfo()
        if S1_locs is None:
            continue

        for inner_ch_set in rec.ChannelSettings:
            inner_idx = inner_ch_set["channel_nr"]
            inner_ch_id = inner_ch_set["value"]

            bts, time_bts = rec.SignalHandler[inner_idx].GetSegmentedBeats(S1_locs, inner_ch_set["noiseReductionPre"])
            if bts is None:
                continue
            
            # Convert bts and time_bts to lists
            bts_list = [list(beat) if isinstance(beat, np.ndarray) else beat for beat in bts]
            time_bts_list = list(time_bts)

            # Normal beats
            rec_data["all_signals"]["normal"].setdefault(inner_ch_id, [])
            rec_data["mean"]["normal"].setdefault(inner_ch_id, [])
            rec_data["median"]["normal"].setdefault(inner_ch_id, [])
            
            
            #fids_mn = rec.SignalHandler[inner_idx].GetMeanFiducials(S1_locs, inner_ch_set["noiseReductionPre"])
            #rec_data["mean_fiducials"]["normal"].setdefault(inner_ch_id, [])
            
            #if fids_mn is not None:
            #    rec_data["mean_fiducials"]["normal"][inner_ch_id].append({"ch_id": inner_ch_id, "fiducials": fids_mn.to_dict(orient='list')})

            rec_data["all_signals"]["normal"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": bts_list, "time": time_bts_list})
            rec_data["mean"]["normal"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.mean(bts, axis=1)), "time": time_bts_list})
            rec_data["median"]["normal"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.median(bts, axis=1)), "time": time_bts_list})

            # S2 warped beats
            if S2_locs is not None:
                warp_bts, _ = rec.SignalHandler[inner_idx].GetSegmentedWarpedBeats(S1_locs, S2_locs, inner_ch_set["noiseReductionPre"])
                
                rec_data["all_signals"]["s2warp"].setdefault(inner_ch_id, [])
                rec_data["mean"]["s2warp"].setdefault(inner_ch_id, [])
                rec_data["median"]["s2warp"].setdefault(inner_ch_id, [])

                if warp_bts is not None:
                    warp_bts_list = [list(beat) if isinstance(beat, np.ndarray) else beat for beat in warp_bts]
                    rec_data["all_signals"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": warp_bts_list, "time": time_bts_list})
                    rec_data["mean"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.mean(warp_bts, axis=1)), "time": time_bts_list})
                    rec_data["median"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.median(warp_bts, axis=1)), "time": time_bts_list})
                else:
                    rec_data["all_signals"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": bts_list, "time": time_bts_list})
                    rec_data["mean"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.mean(bts, axis=1)), "time": time_bts_list})
                    rec_data["median"]["s2warp"][inner_ch_id].append({"ch_id": inner_ch_id, "signal": list(np.median(bts, axis=1)), "time": time_bts_list})
    return rec_data
    
    
