import pandas as pd
import streamlit as st


def render_related_tables(sections: list[tuple[str, pd.DataFrame]], key_prefix: str = "rel") -> None:
    """Render one or more related DataFrames cleanly with counts and empty-state feedback."""
    if not sections:
        return

    st.markdown("### Linked Records Across Related Tables")
    for idx, (title, df) in enumerate(sections):
        with st.expander(f"{title} ({len(df)} record(s))", expanded=(idx == 0)):
            if df is None or df.empty:
                st.info(f"No linked records found for: {title}")
            else:
                st.dataframe(df, use_container_width=True, hide_index=True, key=f"{key_prefix}_{idx}_{title}")