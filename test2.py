import requests
import random
import json
import numpy as np
from LoadingModule.LoadingTools.ChannelSettingsReader import ChannelSettingsReader
xml_file = 'C:/Users/ZD94OW/OneDrive - Aalborg Universitet/SeismicHeart/TestDataSeismicHeart/ChannelSettings.xml'
chlrdr = ChannelSettingsReader(xml_file)

json_file = 'C:/Users/ZD94OW/Downloads/data_0b29f259-5fde-42f6-aa07-854213692831_1_14_2026 3_00_00 AM_1_14_2026 10_10_03 AM.json'
with open(json_file, "r") as f:
    data = json.load(f)


keys_to_keep = ["MessageId", "Body","TimeOfRecording"]
recordings = [{k: d[k] for k in keys_to_keep} for d in data]
extra_keys = {
    "Fs": 5000,
    "ChannelSettings": chlrdr.col_settings}
for d in recordings:
    d.update(extra_keys)
    
