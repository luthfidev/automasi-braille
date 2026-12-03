from dataclasses import asdict, dataclass
import re
from app.core.config import settings

HEADING_BOX_MARKER = "/* @dynamic-heading-box */"
FINAL_BORDER_MARKER = "/* @dynamic-final-border */"
PAGE_BLOCK_RE = re.compile(
    r"/\*\s*@dynamic-page-start\s*\*/.*?/\*\s*@dynamic-page-end\s*\*/",
    re.DOTALL,
)

@dataclass(frozen=True)
class LayoutConfig:
    cols: int = settings.BRAILLE_COLS
    rows: int = settings.BRAILLE_ROWS
    binding_margin: int = settings.BRAILLE_BINDING_MARGIN
    duplex: bool = True
    heading_box: bool = False

    def __post_init__(self):
        if not (25 <= self.cols <= 44):
            raise ValueError("cols harus berada pada rentang 25..44.")
        if not (20 <= self.rows <= 32):
            raise ValueError("rows harus berada pada rentang 20..32.")
        if not (0 <= self.binding_margin <= 8):
            raise ValueError("binding_margin harus berada pada rentang 0..8.")
        if self.cols - self.binding_margin < 20:
            raise ValueError("Lebar area konten (cols - binding_margin) minimal 20 sel.")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "LayoutConfig":
        if not data:
            return cls()
        return cls(
            cols=int(data.get("cols", settings.BRAILLE_COLS)),
            rows=int(data.get("rows", settings.BRAILLE_ROWS)),
            binding_margin=int(data.get("binding_margin", settings.BRAILLE_BINDING_MARGIN)),
            duplex=bool(data.get("duplex", True)),
            heading_box=bool(data.get("heading_box", False)),
        )

def _build_heading_box_scss() -> str:
    return """    section > h1, section > h2 {
        border: ⠒ ⠸ ⠒ ⠇;
        padding: 0 1;
        margin-top: 1;
        margin-bottom: 1;
    }"""

def _build_final_border_scss(cfg: LayoutConfig) -> str:
    """Kepmendiknas No. 53/U/2000 Bagian D.15: garis tutup titik 2-5 maks 2/3 baris di tengah."""
    content_width = cfg.cols - cfg.binding_margin
    border_len = max(1, (content_width * 2) // 3)
    dots = "⠒" * border_len
    return f"""    hr.final-border {{
        display: block;
        text-align: center;
        text-indent: 0;
        margin-top: 1;
        page-break-before: avoid;
    }}

    hr.final-border::before {{
        content: "{dots}";
        text-transform: none;
    }}"""

def _build_left_margin_content(expr: str, margin: int) -> str:
    if margin <= 0:
        return f"            content: {expr};"
    pad = " " * margin
    return f'            content: {expr} "{pad}";\n            white-space: pre-wrap;'

def _build_page_rules_scss(cfg: LayoutConfig) -> str:
    base_section = f"""    /* @dynamic-page-start */
    section.frontmatter {{
        page: frontmatter;
    }}

    section.mainmatter {{
        page: mainmatter;
        counter-set: page 1;
    }}

    @page {{
        size: {cfg.cols} {cfg.rows};
        margin-top: 1;
        margin-bottom: 1;

        @top-right {{
            text-transform: id-braille;
            display: block;
            text-align: right;
        }}

        @bottom-right {{
            text-transform: id-braille;
            display: block;
            text-align: right;
        }}
    }}
"""

    if not cfg.duplex:
        return base_section + f"""
    @page frontmatter {{
        margin-left: {cfg.binding_margin};
        @top-right {{
            content: counter(page, lower-roman);
        }}
        @bottom-right {{
            content: string(print-page);
        }}
    }}

    @page mainmatter {{
        margin-left: {cfg.binding_margin};
        @top-right {{
            content: counter(page, decimal);
        }}
        @bottom-right {{
            content: string(print-page);
        }}
    }}
    /* @dynamic-page-end */"""

    fm_left_top = _build_left_margin_content("counter(page, lower-roman)", cfg.binding_margin)
    fm_left_bot = _build_left_margin_content("string(print-page)", cfg.binding_margin)
    mm_left_top = _build_left_margin_content("counter(page, decimal)", cfg.binding_margin)
    mm_left_bot = _build_left_margin_content("string(print-page)", cfg.binding_margin)

    return base_section + f"""
    @page frontmatter:right {{
        margin-left: {cfg.binding_margin};
        @top-right {{
            content: counter(page, lower-roman);
        }}
        @bottom-right {{
            content: string(print-page);
        }}
    }}

    @page frontmatter:left {{
        margin-right: {cfg.binding_margin};
        @top-right {{
{fm_left_top}
        }}
        @bottom-right {{
{fm_left_bot}
        }}
    }}

    @page mainmatter:right {{
        margin-left: {cfg.binding_margin};
        @top-right {{
            content: counter(page, decimal);
        }}
        @bottom-right {{
            content: string(print-page);
        }}
    }}

    @page mainmatter:left {{
        margin-right: {cfg.binding_margin};
        @top-right {{
{mm_left_top}
        }}
        @bottom-right {{
{mm_left_bot}
        }}
    }}
    /* @dynamic-page-end */"""

def render_layout_scss(cfg: LayoutConfig, template_path: str | None = None) -> str:
    src_path = template_path or settings.GLOBAL_SCSS_PATH
    with open(src_path, "r", encoding="utf-8") as f:
        template = f.read()

    if HEADING_BOX_MARKER not in template:
        raise ValueError(f"Penanda {HEADING_BOX_MARKER} tidak ditemukan di {src_path}")
    if not PAGE_BLOCK_RE.search(template):
        raise ValueError(f"Blok @dynamic-page-start/end tidak ditemukan di {src_path}")
    if FINAL_BORDER_MARKER not in template:
        raise ValueError(f"Penanda {FINAL_BORDER_MARKER} tidak ditemukan di {src_path}")

    heading_block = _build_heading_box_scss() if cfg.heading_box else ""
    rendered = template.replace(HEADING_BOX_MARKER, heading_block, 1)
    rendered = rendered.replace(FINAL_BORDER_MARKER, _build_final_border_scss(cfg), 1)
    rendered = PAGE_BLOCK_RE.sub(lambda _: _build_page_rules_scss(cfg), rendered, count=1)
    return rendered