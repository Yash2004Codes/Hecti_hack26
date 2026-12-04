"""Visual layer for the Streamlit app: one stylesheet, no user content.

The one deliberate accent: a verified quote looks like a highlighter mark on paper evidence.
User and model text never goes through unsafe HTML; it is escaped Markdown (see logic.md_escape).
"""

CSS = """
<style>
:root { --ink:#18213A; --muted:#5B6478; --mark:#FFE58A; --ok:#1E7A4F; --risk:#B4372F; }
.block-container { max-width: 1080px; padding-top: 2.2rem; }
h1 { letter-spacing: -0.02em; font-weight: 750; }
.st-key-hero h2 { font-size: 2.1rem; line-height: 1.15; letter-spacing: -0.02em; margin: 0; }
.st-key-hero p { color: var(--muted); font-size: 1.05rem; max-width: 62ch; }
[class*="st-key-card-"] blockquote {
  border-left: none; margin: .4rem 0 .5rem 0; padding: 0;
  font-family: Georgia, "Iowan Old Style", "Times New Roman", serif; font-size: 1.08rem;
}
[class*="st-key-card-"] blockquote p {
  display: inline; padding: .05em .25em; color: var(--ink);
  background: linear-gradient(104deg, rgba(255,229,138,0) 0.6%, var(--mark) 2.4%,
              rgba(255,229,138,.85) 96%, rgba(255,229,138,0) 99%);
  box-decoration-break: clone; -webkit-box-decoration-break: clone;
}
[class*="st-key-card-done-"] { opacity: .62; }
[class*="st-key-card-done-"]:hover, [class*="st-key-card-done-"]:focus-within { opacity: 1; }
.st-key-sidebar-run [data-testid="stMetricValue"] { font-size: 1.3rem; }
.st-key-preview h1 { font-size: 1.6rem; }
.st-key-preview h2 { font-size: 1.2rem; margin-top: 1.2rem; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>
"""
