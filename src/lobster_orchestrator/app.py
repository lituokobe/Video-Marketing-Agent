from fastapi import FastAPI

from lobster_orchestrator.api.routes import router


app = FastAPI(title="Lobster Orchestrator", version="0.1.0")
app.include_router(router)
