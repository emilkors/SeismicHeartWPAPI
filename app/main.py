from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from app.endpoints import router

app = FastAPI(
    title="Subject Recording Processing API",
    version="1.0.0",
)

app.add_middleware(GZipMiddleware, 
                   minimum_size = 4000)




origins = ["http://localhost:5166"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,      # Or ["*"] for all origins (not recommended for production)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)