from fastapi import APIRouter, HTTPException, Body
from app.schemas import SubjectInitializationRequest, SubjectInitializationResponse, RecordingInput
from app.services import process_subject_recordings, initialize_subject, run_fiducials, run_complete_segmentation#, run_complete_segmentation_old
from typing import List
from fastapi.responses import JSONResponse
from typing import Any, Dict, List
import json
# ----------------------------
# Helper to prepare DB-ready row
# ----------------------------
def prepare_recording_for_db(message_id: str, recording: dict):
    fiducials = recording["fiducials"]  # dict of channels
    db_row = {
        "MessageId": message_id,
        "TimeOfRecording": recording["init_results"]["TimeOfRecording"],
        "AccelerometerPosition": recording["init_results"]["accelerometer_position"],
        "AccelerometerSQI": recording["init_results"]["accelerometer_sqi"],
        "InitAlgorithmVersion": recording["init_results"]["algorithm_version"],
        "SegmAlgorithmVersion": fiducials["algo_version"],
        # Serialize everything except algo_version
        "FiducialsJson": json.dumps({k: v for k, v in fiducials.items() if k != "algo_version"})
    }
    return db_row
router = APIRouter()
@router.post("/process_recordings")
def process_subject_recordings_endpoint(recordings: List[RecordingInput]):
    try:
        # Call your processing service
        results = process_subject_recordings(recordings)

        # Convert to DB-ready rows
        db_ready = [prepare_recording_for_db(msg_id, rec) for msg_id, rec in results.items()]

        # Return DB-ready payload
        return db_ready

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/run_segmentation")
def run_complete_segmentation_endpoint(rec_input: RecordingInput):
    try:
        results = run_complete_segmentation(rec_input)

        return {
            "recording_id": rec_input.MessageId,
            "results": results
        }
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))










@router.post("/subjects/initialize",response_model=SubjectInitializationResponse)
def initialize_subject_endpoint(request: SubjectInitializationRequest):
    results = initialize_subject(request)
    return {
        "subject_id": request.subject_id,
        "results": results
    }

@router.post("/subjects/{subject_id}/recordings/fiducials")
def run_fiducials_endpoint(subject_id: str, rec_inputs: List[RecordingInput] = Body(...)):
    try:
        results = run_fiducials(subject_id, rec_inputs)
        return {"status": "success", "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
    



