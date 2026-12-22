import streamlit as st
from utils.api_dispatcher import VOICE


async def run():
    st.header("BOBnet voice")
    st.text(VOICE)
    st.caption("These are the instructions used for model drafts. BOBnet cannot represent Bob or authorize a release.")
