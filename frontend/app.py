import os, re, io, json
from datetime import datetime
from difflib import get_close_matches

import pandas as pd
import streamlit as st
from pathlib import Path
import streamlit as st
import base64

# Hide Streamlit default menu, footer, and header
st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}   /* Hides the hamburger menu */
    footer {visibility: hidden;}      /* Hides 'Made with Streamlit' footer */
    header {visibility: hidden;}      /* Hides the default top header */
    </style>
    """,
    unsafe_allow_html=True
)


# Get the logo path
LOGO_PATH = Path(__file__).parent / "content" / "logo.jpeg"

# Convert image to base64 for embedding
def get_base64_logo(image_path):
    with open(image_path, "rb") as f:
        data = f.read()
    return base64.b64encode(data).decode()

logo_base64 = get_base64_logo(LOGO_PATH)

# Sticky header with logo + title
st.markdown(
    f"""
    <style>
    .govhack-header {{
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        height: 70px;
        background-color: white;
        border-bottom: 1px solid #ddd;
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 1000;
        padding: 10px;
    }}
    .govhack-header img {{
        height: 40px;
        margin-right: 12px;
    }}
    .govhack-header h1 {{
        font-size: 22px;
        color: #002b5c;
        margin: 0;
    }}
    .block-container {{
        padding-top: 90px !important;
    }}
    </style>

    <div class="govhack-header">
        <img src="data:image/jpeg;base64,{logo_base64}" alt="GovHack Assistant"/>
        <h1>GovHack Assistant</h1>
    </div>
    """,
    unsafe_allow_html=True
)


# ---------------- Data ----------------
DATA_DIR = Path(__file__).parent / "data"
CONTENT_DIR = Path(__file__).parent / "content"

def load_csv(name: str):
    path = DATA_DIR / name
    try:
        return pd.read_csv(path)
    except Exception:
        return None

shops = load_csv("stoshops.csv")
mbs   = load_csv("mbs-group-2016-july.csv")
imm   = load_csv("immigration.csv")

def load_card(stem: str):
    p = CONTENT_DIR / f"{stem}.md"
    return p.read_text(encoding="utf-8") if p.exists() else None


# ---------------- Tiny NLU ----------------
STATE_ALIASES = {
    "nsw":"NSW","new south wales":"NSW","vic":"VIC","victoria":"VIC","qld":"QLD","queensland":"QLD",
    "sa":"SA","south australia":"SA","wa":"WA","western australia":"WA","tas":"TAS","tasmania":"TAS",
    "nt":"NT","northern territory":"NT","act":"ACT","australian capital territory":"ACT",
}
STATE_RE = re.compile(r"\b(" + "|".join(map(re.escape, STATE_ALIASES.keys())) + r")\b", re.I)
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

def parse_state(text: str):
    m = STATE_RE.search(text);  return STATE_ALIASES[m.group(1).lower()] if m else None
def parse_year(text: str):
    m = YEAR_RE.search(text);   return int(m.group(0)) if m else None

def intent_and_slots(q: str):
    ql = q.lower().strip()

    # Medicare card replacement
    if "medicare" in ql and "card" in ql and any(x in ql for x in ["lost", "replace", "new", "missing", "stolen"]):
        return "guide", {"card": "medicare_card_replacement"}

    # Rent Assistance
    if "rent" in ql and any(x in ql for x in ["assistance", "help", "support"]):
        return "guide", {"card": "rent_assistance"}

    # Family Tax Benefit
    if "family" in ql and "tax" in ql:
        return "guide", {"card": "family_tax_benefit"}

    # ✅ New: Tax Return
    if "tax return" in ql or "apply for tax" in ql or "lodge tax" in ql:
        return "guide", {"card": "tax_returns"}

    # Service Tasmania lookup
    if "service" in ql and ("centre" in ql or "center" in ql or "tasmania" in ql):
        m = re.search(r"\b(in|near)\s+([a-zA-Z \-']+)$", ql)
        place = m.group(2).strip().title() if m else None
        return "service_centre_lookup", {"place": place}

    # Medicare stats
    if "medicare" in ql and any(k in ql for k in ["benefit", "mbs", "services", "spent", "paid"]):
        return "medicare_stats", {"state": parse_state(ql), "year": parse_year(ql)}

    # Immigration
    if "immigration" in ql or "migrant" in ql or "new arrival" in ql:
        return "immigration_info", {"year": parse_year(ql)}

    return "unknown", {}


# ---------------- Service Tasmania lookup ----------------
def find_service_locations(place: str | None):
    """Return matching Service Tasmania locations (Title/Address contains place),
    with a fuzzy fallback. Shows up to 20 results."""
    if shops is None or shops.empty:
        return None

    df = shops.copy()
    df.columns = [c.strip().lower() for c in df.columns]

    title_col = "title"
    addr_col  = "address"
    hours_col = "hours"
    map_col   = "googlemap"

    keep_cols = [c for c in [title_col, addr_col, hours_col, map_col] if c in df.columns]

    # If user didn't give a place, show a few by default
    if not place:
        return df[keep_cols].head(20)

    # 1) direct contains on Title/Address (note: pandas uses .str.contains, not str_contains)
    mask = False
    if title_col in df.columns:
        mask = df[title_col].astype(str).str.contains(place, case=False, na=False)
    if addr_col in df.columns:
        mask = (mask | df[addr_col].astype(str).str.contains(place, case=False, na=False)) if isinstance(mask, pd.Series) else df[addr_col].astype(str).str.contains(place, case=False, na=False)

    hits = df[mask] if isinstance(mask, pd.Series) else pd.DataFrame()
    if not hits.empty:
        return hits[keep_cols].reset_index(drop=True)

    # 2) fuzzy by Title if no direct hits
    if title_col in df.columns:
        choices = df[title_col].dropna().astype(str).tolist()
        best = get_close_matches(place, choices, n=5, cutoff=0.55)
        if best:
            fuzzy = df[df[title_col].isin(best)]
            return fuzzy[keep_cols].reset_index(drop=True)

    return pd.DataFrame(columns=keep_cols)

# ---------------- Answer generator ----------------
def generate_answer(q: str) -> str:
    intent, slots = intent_and_slots(q)
    if intent == "guide":
        md = load_card(slots["card"]);  return md or "Sorry, that guide isn't available yet."
    if intent == "service_centre_lookup":
        place = slots.get("place");  results = find_service_locations(place)
        if results is None: return "I couldn't load the service centre dataset (stoshops.csv)."
        if results.empty:  return f"No service locations matched '{place}'. Try Hobart, Launceston, Glenorchy…"
        lines = []
        for _, r in results.head(3).iterrows():
            title = r.get("title") or r.get("Title","")
            address = r.get("address") or r.get("Address","")
            hours = r.get("hours") or r.get("Hours","")
            link = r.get("googlemap") or r.get("Googlemap","")
            line = f"**{title}**  \n{address}"
            if hours: line += f"  \nHours: {hours}"
            if link:  line += f"  \n[Open in Google Maps]({link})"
            lines.append(line.strip())
        return "Here are nearby Service Tasmania locations:\n\n- " + "\n\n- ".join(lines) + "\n\n_Source: Service Tasmania shop locations (data.gov.au)_"
    if intent == "medicare_stats":
        if mbs is None or mbs.empty: return "I couldn't load the Medicare dataset (mbs-group-2016-july.csv)."
        mdf = mbs.copy(); mdf.columns = [c.strip().title() for c in mdf.columns]
        state = slots.get("state") or "TAS"
        year  = slots.get("year") or (int(mdf["Year"].iloc[0]) if "Year" in mdf.columns else None)
        if year is None: return "Please include a year, e.g., 'How much Medicare benefit in VIC in 2016?'"
        sub = mdf[(mdf["State"] == state) & (mdf["Year"] == year)]
        if sub.empty: return f"No Medicare rows for {state} in {year}. Try a different state/year."
        total_services = int(sub["Services"].sum()); total_benefit = float(sub["Benefit"].sum())
        return (f"**Medicare benefits (MBS) — {state}, {year}**\n\n"
                f"- Total Services: **{total_services:,}**\n"
                f"- Total Benefit: **${total_benefit:,.0f}**\n\n"
                "_Source: Medicare Benefits Schedule — Group Statistics (data.gov.au)_")
    if intent == "immigration_info":
        if imm is None or imm.empty: return "I couldn't load the immigration dataset (immigration.csv)."
        df = imm.copy(); df.columns = [c.strip().upper() for c in df.columns]
        year = slots.get("year")
        if "YEAR" in df.columns and year: df = df[df["YEAR"] == year]
        cols = [c for c in ["NAME","SHIP_NATI","YEAR"] if c in df.columns]
        if df.empty: return f"No immigration rows for year {year}." if year else "No immigration records found."
        bullets = []
        for _, row in df.head(5).iterrows():
            parts = []
            if "NAME" in cols: parts.append(str(row.get("NAME","")))
            if "SHIP_NATI" in cols: parts.append(str(row.get("SHIP_NATI","")))
            if "YEAR" in cols: parts.append(str(row.get("YEAR","")))
            bullets.append(" — ".join([p for p in parts if p]))
        return ("**Immigration snapshot**" + (f" — {year}" if year else "") +
                "\n\n- " + "\n- ".join(bullets) +
                "\n\n_Source: Immigration open data (data.gov.au)_")
    return ("I didn't recognise that. Try:\n"
            "- 'Nearest service centre in Hobart'\n"
            "- 'How much Medicare benefit was paid in VIC in 2016?'\n"
            "- 'Immigration 1920 snapshot'\n"
            "- 'I lost my Medicare card' / 'Am I eligible for Rent Assistance?'")

# ---------------- Sidebar: logo + chat history ----------------
def init_chat_state():
    if "convos" not in st.session_state:
        st.session_state.convos = [{
            "id": 1, "title": "New chat",
            "created": datetime.now().isoformat(timespec="minutes"),
            "messages": []
        }]
        st.session_state.active_idx = 0

def new_chat():
    cid = (st.session_state.convos[-1]["id"] + 1) if st.session_state.convos else 1
    st.session_state.convos.append({"id": cid, "title": "New chat", "created": datetime.now().isoformat(timespec="minutes"), "messages": []})
    st.session_state.active_idx = len(st.session_state.convos) - 1

def delete_chat(idx):
    if 0 <= idx < len(st.session_state.convos):
        st.session_state.convos.pop(idx)
        st.session_state.active_idx = max(0, len(st.session_state.convos) - 1)

def update_title(idx, first_user_message):
    title = first_user_message.strip()
    title = title[:36] + ("…" if len(title) > 36 else "")
    st.session_state.convos[idx]["title"] = title or "New chat"

def export_transcript_md(conv) -> str:
    lines = [f"# {conv['title']}", f"_Created: {conv['created']}_", ""]
    for m in conv["messages"]:
        role = "User" if m["role"] == "user" else "Assistant"
        lines.append(f"**{role}:** {m['content']}")
        lines.append("")
    return "\n".join(lines)

init_chat_state()

with st.sidebar:
    st.markdown("<div class='section-title'>Your chats</div>", unsafe_allow_html=True)
    labels = [f"🗂️ {c['title']}" for c in st.session_state.convos]
    active = st.radio("", options=list(range(len(labels))), format_func=lambda i: labels[i],
                      index=st.session_state.active_idx, label_visibility="collapsed")
    st.session_state.active_idx = active

    # Rename chat
    title_val = st.text_input("Rename chat", value=st.session_state.convos[active]["title"])
    if title_val != st.session_state.convos[active]["title"]:
        st.session_state.convos[active]["title"] = title_val or "New chat"

    c1, c2 = st.columns(2)
    if c1.button("➕ New", use_container_width=True): new_chat()
    if c2.button("🗑️ Delete", use_container_width=True, disabled=(len(st.session_state.convos) <= 1)): delete_chat(st.session_state.active_idx)

    # Download transcript
    conv = st.session_state.convos[st.session_state.active_idx]
    md = export_transcript_md(conv).encode("utf-8")
    st.download_button("⬇️ Download chat", data=md, file_name=f"chat_{conv['id']}.md", mime="text/markdown")

    st.markdown("<div class='section-title'>Datasets</div>", unsafe_allow_html=True)
    st.caption(("✅ stoshops.csv loaded" if shops is not None else "⚠️ stoshops.csv missing"))
    st.caption(("✅ mbs-group-2016-july.csv loaded" if mbs is not None else "⚠️ mbs-group-2016-july.csv missing"))
    st.caption(("✅ immigration.csv loaded" if imm is not None else "⚠️ immigration.csv missing"))

# ---------------- Main Chat ----------------
conv = st.session_state.convos[st.session_state.active_idx]

for msg in conv["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Message")

if prompt:
    # Store the user’s message immediately
    conv["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)   # <- ✅ display user’s text immediately

    if conv["title"] == "New chat":
        update_title(st.session_state.active_idx, prompt)

    # Generate answer
    answer = generate_answer(prompt)
    conv["messages"].append({"role": "assistant", "content": answer})
    with st.chat_message("assistant"):
        st.markdown(answer)

