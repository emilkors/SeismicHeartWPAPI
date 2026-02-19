from pydantic import BaseModel, Field
from typing import List, Dict, Any

# Result for a single channel
class ChannelSegmentationResult(BaseModel):
    full_signal: List[float]
    aligned_signals: List[List[float]]
    warped_signals: List[List[float]]
    mean_signal_aligned: List[float]
    mean_signal_warped: List[float]
    median_signal_aligned: List[float]
    median_signal_warped: List[float]
    fiducial_points: List[float]

# Light initialization result for a recording
class RecordingInitResult(BaseModel):
    TimeOfRecording: str
    accelerometer_position: str
    accelerometer_sqi: float
    algorithm_version: str

# Recording heavy algorithm results (per channel)
class RecordingHeavyResult(BaseModel):
    channels: Dict[str, ChannelSegmentationResult]  # e.g., xax, yax, zax, ecg

# Recording output schema (for GET endpoint)
class RecordingOutput(BaseModel):
    MessageId: str
    TimeOfRecording: str
    acc_pos: str
    acc_sqi: float
    heavy_results: Dict[str, ChannelSegmentationResult] = None

# Request to initialize a subject
class RecordingInput(BaseModel):
    MessageId: str
    Fs: float
    Body: str
    ChannelSettings: List[Dict[str, Any]]
    TimeOfRecording: str



class SubjectInitializationRequest(BaseModel):
    subject_id: str
    recordings: List[RecordingInput]

class SubjectInitializationResponse(BaseModel):
    subject_id: str
    results: Dict[str,Any]
