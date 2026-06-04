from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import exports, props, venues, projects

app = FastAPI(
    title="IAM OpenStore Layout API",
    description="Backend for the IP pop-up store layout planning wizard",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(props.router)
app.include_router(venues.router)
app.include_router(projects.router)
app.include_router(exports.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
