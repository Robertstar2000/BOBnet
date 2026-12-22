import streamlit as st


def review(context, online):
    st.subheader("Human review")
    st.text(context["impact"])
    st.caption("Check permission, privacy, potential harm and remaining uncertainty. Stop if any issue is unresolved.")
    allowed = st.checkbox("I reviewed the impact and authorize this draft and local record.")
    consent = online and st.checkbox("Send the displayed context to OpenAI once. Usage charges may apply.")
    return allowed, consent


async def run():
    st.header("Ethics and permissions")
    st.write("Integrity, empathy, responsibility and justice guide the review. No automatic ethics verdict is issued.")
    pending = st.session_state.get("pending")
    if pending and pending[0] == st.session_state.project.strip():
        st.text(pending[2]["impact"])
    st.info("Review affected people, data rights and risks in Goals. Skills requires explicit approval for each run.")
