import requests
import random
import json
import numpy as np
from LoadingModule.LoadingTools.ChannelSettingsReader import ChannelSettingsReader
xml_file = 'C:/Users/ZD94OW/OneDrive - Aalborg Universitet/SeismicHeart/TestDataSeismicHeart/ChannelSettings.xml'
chlrdr = ChannelSettingsReader(xml_file)
channel_settings = chlrdr.col_settings
#channel_settings[0]["channel_nr"] = "1"

#json_file = 'C:/Users/ZD94OW/Downloads/data_0b29f259-5fde-42f6-aa07-854213692831_1_14_2026 3_00_00 AM_1_14_2026 10_10_03 AM.json'
json_file = 'C:/Users/ZD94OW/SeismicHeartLocal/Data/DataSeismicHeart/JSON Files/3badb98e-f03a-4ebc-82ce-b33190a08f3a.json'
with open(json_file, "r") as f:
    data = json.load(f)


keys_to_keep = ["MessageId", "Body","TimeOfRecording"]
recordings = [{k: d[k] for k in keys_to_keep} for d in data]
extra_keys = {
    "Fs": 5000,
    "ChannelSettings": channel_settings}
for d in recordings:
    d.update(extra_keys)
#%%
BASE_URL = "http://127.0.0.1:8000"
#BASE_URL = "http://seismicheart-containerapp.eastus.azurecontainer.io:8000"


subject_id = "0b29f259-5fde-42f6-aa07-854213692831"

recordings_to_run = recordings[0:3]

resp = requests.post(f"{BASE_URL}/process_recordings",json=recordings_to_run)
data = resp.json()

#%%
from LoadingModule import Recording
import pandas as pd
recto = recordings[2]
rec = Recording.from_json(recto['ChannelSettings'],recto['Fs'], recto['MessageId'])

rec.SetSignalHandlers(data_matrix=recto['Body'], segment_SCG=1, segment_ECG=1, get_maps=0)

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

#%%
recording_to_run = recordings[89]  # example

resp = requests.post(f"{BASE_URL}/run_segmentation", json=recording_to_run)

az container start \
  --resource-group SeismicHeartResourceGroup \
  --name seismicheart-containerapp


resp.status_code

print(resp.headers.get("Content-Encoding"))  # should print 'gzip'
print(len(resp.content)/1024/1024, "MB")    # compressed size

data = resp.json()


#%%
import base64
import zlib
import io
import numpy as np

def decode_array(encoded_str: str) -> np.ndarray:
    """
    Decode a base64+zlib+NumPy encoded array back into a NumPy array.
    """
    # Step 1: base64 decode
    compressed_bytes = base64.b64decode(encoded_str)
    
    # Step 2: decompress zlib
    npy_bytes = zlib.decompress(compressed_bytes)
    
    # Step 3: load from BytesIO using numpy
    buf = io.BytesIO(npy_bytes)
    arr = np.load(buf, allow_pickle=False)
    
    return arr

dc_array = decode_array(data['results']['all_signals']['normal']['SCG sternum Z'][1]['signal'])

dc_array2 = decode_array(data['results']['full_signal']['SCG sternum Z']['signal'])