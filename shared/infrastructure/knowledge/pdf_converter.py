"""Local Marker PDF-to-Markdown converter with physical page count verification."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from shared.infrastructure.knowledge.chunking import markdown_pages


def write_atomic(path: Path, content: bytes) -> None:
    """Atomically write bytes to disk via a same-directory temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        pending = Path(handle.name)
        handle.write(content)
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def resolve_marker_command(command: str) -> str:
    """Resolve the configured Marker executable path or raise FileNotFoundError."""
    raw = (command or "").strip()
    if not raw:
        raise FileNotFoundError("未配置 MARKER_COMMAND")
    candidate = Path(raw)
    if candidate.is_file():
        return str(candidate.resolve())
    found = shutil.which(raw)
    if found:
        return str(Path(found).resolve())
    raise FileNotFoundError(f"本机 Marker 可执行文件不可用: {raw}")


def count_pdf_pages(marker_command: str, pdf_path: Path) -> int:
    """Return physical PDF page count using pypdf if installed, else Marker's pypdfium2."""
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        return len(PdfReader(str(pdf_path)).pages)
    except ImportError:
        pass

    resolved = Path(resolve_marker_command(marker_command))
    interpreter = resolved.with_name("python.exe")
    if not interpreter.is_file():
        interpreter = resolved.with_name("python")
    if not interpreter.is_file():
        raise FileNotFoundError("无法定位 Marker 同目录 Python 解释器以校验 PDF 页数")

    code = (
        "import sys; from pypdfium2 import PdfDocument; "
        "doc = PdfDocument(sys.argv[1]); print(len(doc)); doc.close()"
    )
    result = subprocess.run(
        [str(interpreter), "-B", "-c", code, str(pdf_path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    pages = int(result.stdout.strip())
    if pages <= 0:
        raise ValueError("PDF 页数异常")
    return pages


def render_pdf_page(marker_command: str, pdf_path: Path, page: int) -> bytes:
    """Render a 1-based physical PDF page to PNG bytes using Marker's bundled pypdfium2."""
    if page < 1:
        raise ValueError("页码必须大于等于 1")
    resolved = Path(resolve_marker_command(marker_command))
    interpreter = resolved.with_name("python.exe")
    if not interpreter.is_file():
        interpreter = resolved.with_name("python")
    if not interpreter.is_file():
        raise FileNotFoundError("无法定位 Marker 同目录 Python 解释器以渲染 PDF 页面")

    code = (
        "import sys; from io import BytesIO; from pypdfium2 import PdfDocument; "
        "pdf = PdfDocument(sys.argv[1]); page = pdf[int(sys.argv[2]) - 1]; "
        "scale = min(1.6, 1600 / max(page.get_size())); "
        "buffer = BytesIO(); page.render(scale=scale).to_pil().save(buffer, format='PNG'); "
        "pdf.close(); sys.stdout.buffer.write(buffer.getvalue())"
    )
    result = subprocess.run(
        [str(interpreter), "-B", "-c", code, str(pdf_path), str(page)],
        check=True,
        capture_output=True,
        timeout=30,
    )
    if not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PDF 页面渲染未返回有效 PNG 图像")
    return result.stdout


def _build_marker_argv(resolved_command: str) -> list[str]:
    """Build relocatable Marker CLI argv (handles copied Windows venv .exe wrappers)."""
    cmd_path = Path(resolved_command)
    if cmd_path.name.lower() in {"marker_single.exe", "marker_single"}:
        for candidate_name in ("python.exe", "python"):
            interpreter = cmd_path.with_name(candidate_name)
            if interpreter.is_file():
                return [
                    str(interpreter),
                    "-B",
                    "-c",
                    "from marker.scripts.convert_single import convert_single_cli; "
                    "convert_single_cli()",
                ]
    return [resolved_command]


def convert_pdf(
    marker_command: str,
    pdf_path: Path,
    output_path: Path,
    *,
    timeout_seconds: int = 1800,
) -> tuple[str, int]:
    """Convert PDF to paginated Markdown via Marker and verify all physical pages exist."""
    resolved = resolve_marker_command(marker_command)
    expected_pages = count_pdf_pages(resolved, pdf_path)

    with TemporaryDirectory(dir=pdf_path.parent) as work:
        cache = Path(resolved).resolve().parents[1] / "model-cache"
        env = os.environ | {
            "XDG_CACHE_HOME": str(cache),
            "HF_HOME": str(cache / "huggingface"),
            "MODEL_CACHE_DIR": str(cache / "datalab"),
        }
        subprocess.run(
            [
                *_build_marker_argv(resolved),
                str(pdf_path),
                "--output_dir",
                work,
                "--output_format",
                "markdown",
                "--paginate_output",
                "--mode",
                "fast",
            ],
            check=True,
            timeout=timeout_seconds,
            capture_output=True,
            env=env,
        )
        markdown_files = list(Path(work).rglob("*.md"))
        if len(markdown_files) != 1:
            raise ValueError(f"Marker 未生成唯一的 Markdown 文件（实际 {len(markdown_files)} 个）")
        content = markdown_files[0].read_text(encoding="utf-8")
        pages = markdown_pages(content)
        if list(pages) != list(range(1, expected_pages + 1)):
            raise ValueError("Marker 输出页码未能完整覆盖原 PDF 所有页面")
        write_atomic(output_path, content.encode("utf-8"))
        return content, expected_pages
