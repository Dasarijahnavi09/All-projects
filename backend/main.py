from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd

app = FastAPI()
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

shops = pd.read_csv("data/stoshops.csv")
mbs   = pd.read_csv("data/mbs-group-2016-july.csv")
imm   = pd.read_csv("data/immigration.csv")

@app.get("/locations")
def locations(q: str | None = None, limit: int = 10):
    df = shops.copy()
    cols = [c.lower() for c in df.columns]; df.columns = cols
    keep = [c for c in ["title","address","hours","googlemap"] if c in df.columns]
    if q:
        m = False
        if "title" in df: m = df["title"].str.contains(q, case=False, na=False)
        if "address" in df: m = m | df["address"].str.contains(q, case=False, na=False)
        df = df[m] if isinstance(m, pd.Series) else df
    return df[keep].head(limit).to_dict(orient="records")

@app.get("/mbs")
def mbs_stats(state: str = "TAS", year: int | None = None):
    df = mbs.copy()
    df.columns = [c.strip().title() for c in df.columns]
    if year is None:
        year = int(df["Year"].iloc[0])
    sub = df[(df["State"] == state) & (df["Year"] == year)]
    return {
        "state": state,
        "year": year,
        "total_services": int(sub["Services"].sum()) if not sub.empty else 0,
        "total_benefit": float(sub["Benefit"].sum()) if not sub.empty else 0.0
    }

@app.get("/immigration")
def immigration(year: int | None = None, limit: int = 20):
    df = imm.copy()
    df.columns = [c.strip().upper() for c in df.columns]
    if year and "YEAR" in df.columns:
        df = df[df["YEAR"] == year]
    keep = [c for c in ["YEAR","NAME","NAME_TTL","SHIP_NATI","NOMINATC","DIGITAL_OBJECT_URL_TEXT"] if c in df.columns]
    return df[keep].head(limit).to_dict(orient="records")
