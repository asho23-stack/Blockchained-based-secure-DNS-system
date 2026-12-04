"""
ChainDNS - Blockchain-inspired DNS System
Main FastAPI application entry point
"""
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from models import init_db
from routes import router
from seed_route import seed_router
import solana_client


from anomaly.detector import init_anomaly_db
from anomaly.middleware import AnomalyDetectionMiddleware
from anomaly.routes import router as anomaly_router   


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and Solana wallet on startup"""
    init_db()
    init_anomaly_db()
    print("Database initialized successfully")

    # Initialize Solana wallet
    wallet = solana_client.load_or_create_wallet()
    print(f"[ChainDNS] Solana wallet loaded. Public key: {wallet.pubkey()}")

    yield
    print("Application shutting down")


app = FastAPI(
    title="ChainDNS",
    description="""
    A blockchain-inspired DNS system with immutable records.

    ## Features
    - **Immutable Records**: Records are never truly deleted or modified
    - **Audit Trail**: Complete history of all changes is preserved
    - **Chain Verification**: Verify integrity of record chains like blockchain
    - **Soft Deletes**: Deletion creates a marker, original data preserved

    ## How It Works
    - **Create**: Adds a new record to the chain
    - **Update**: Creates a new record, marks old one as inactive (chain link preserved)
    - **Delete**: Creates a deletion marker, original record preserved
    - **History**: View complete audit trail of all changes
    - **Verify**: Validate chain integrity using cryptographic hashes
    """,
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)
app.include_router(seed_router)
app.include_router(anomaly_router)     
app.add_middleware(AnomalyDetectionMiddleware)  


@app.get("/", tags=["Health"])
async def root():
    """Health check endpoint"""
    return {
        "message": "ChainDNS API is running",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Detailed health check"""
    return {
        "status": "healthy",
        "service": "ChainDNS",
        "database": "SQLite3"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
