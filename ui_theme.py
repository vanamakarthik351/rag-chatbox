"""
ui_theme.py — Custom CSS injected on top of the base dark theme (.streamlit/config.toml)
for a more polished look: gradient accents, styled tabs/buttons/cards, etc.

This targets Streamlit's stable data-testid attributes rather than generated
class names, but Streamlit's internal DOM can still shift between versions --
if a future upgrade changes something, the app keeps working fully, it just
looks slightly less styled until this file is refreshed.
"""

CUSTOM_CSS = """
<style>
/* ---- App background: subtle depth gradient instead of flat color ---- */
.stApp {
    background: radial-gradient(circle at 15% 0%, #171b2b 0%, #0d0f17 45%, #0a0c12 100%);
}

/* ---- Sidebar ---- */
[data-testid="stSidebar"] {
    background: #12141f;
    border-right: 1px solid #232838;
}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
    color: #e5e7eb;
}

/* ---- Headings: gradient text for the main title ---- */
h1 {
    background: linear-gradient(90deg, #a855f7, #818cf8, #22d3ee);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    font-weight: 800;
    letter-spacing: -0.02em;
}
h2, h3 {
    color: #e5e7eb;
}

/* ---- Tabs ---- */
.stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    border-bottom: 1px solid #232838;
}
.stTabs [data-baseweb="tab"] {
    background-color: transparent;
    border-radius: 10px 10px 0 0;
    padding: 10px 20px;
    color: #9ca3af;
    font-weight: 600;
    transition: all 0.15s ease;
}
.stTabs [data-baseweb="tab"]:hover {
    color: #d1d5db;
    background: rgba(139, 92, 246, 0.08);
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(180deg, rgba(168,85,247,0.16), rgba(34,211,238,0.06)) !important;
    color: #f3f4f6 !important;
    box-shadow: inset 0 -2px 0 #a855f7;
}

/* ---- Buttons ---- */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
    border-radius: 10px;
    border: 1px solid #2f3348;
    background: #1a1e2e;
    color: #e5e7eb;
    font-weight: 500;
    transition: all 0.15s ease;
}
.stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
    border-color: #a855f7;
    color: #c4b5fd;
    transform: translateY(-1px);
    box-shadow: 0 4px 14px rgba(139, 92, 246, 0.18);
}
button[kind="primary"] {
    background: linear-gradient(90deg, #8b5cf6, #6366f1) !important;
    border: none !important;
    color: white !important;
    font-weight: 600;
}
button[kind="primary"]:hover {
    filter: brightness(1.12);
    box-shadow: 0 4px 18px rgba(139, 92, 246, 0.35);
}

/* ---- Cards (flashcards, bordered containers) ---- */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #141827;
    border: 1px solid #262b3d !important;
    border-radius: 14px;
}

/* ---- Chat messages ---- */
[data-testid="stChatMessage"] {
    background: #141827;
    border-radius: 14px;
    border: 1px solid #21263a;
}

/* ---- Text / inputs ---- */
.stTextInput input, .stTextArea textarea, .stNumberInput input {
    background: #0f1220 !important;
    border-radius: 8px !important;
    border: 1px solid #2a2e42 !important;
    color: #e5e7eb !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #8b5cf6 !important;
    box-shadow: 0 0 0 1px #8b5cf6 !important;
}

/* ---- File uploader ---- */
[data-testid="stFileUploaderDropzone"] {
    background: #0f1220;
    border: 1.5px dashed #3a3f57;
    border-radius: 12px;
}

/* ---- Alerts (success/error/info/warning) ---- */
.stAlert {
    border-radius: 10px;
}

/* ---- Sliders ---- */
[data-testid="stSlider"] [role="slider"] {
    background-color: #a855f7;
}

/* ---- Dividers ---- */
hr {
    border-color: #232838 !important;
}

/* ---- Checkbox / radio labels ---- */
.stCheckbox label, .stRadio label {
    color: #d1d5db;
}

/* ---- Auth page card ---- */
.auth-card {
    background: #141827;
    border: 1px solid #262b3d;
    border-radius: 18px;
    padding: 2.2rem 2.2rem 1.4rem 2.2rem;
    box-shadow: 0 20px 60px rgba(0,0,0,0.35);
}
.auth-subtitle {
    color: #9ca3af;
    margin-bottom: 1.4rem;
}
</style>
"""


def inject_custom_css(st):
    """Call once near the top of the app, after st.set_page_config()."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
