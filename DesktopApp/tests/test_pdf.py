"""Opening PDFs, the PDF tools, and saving the PDF a tool makes."""
import io

import pytest
from PIL import Image

from controllers.editor_controller import EditorController
from engine.engine import Engine
from engine.errors import EngineError
from engine.image_loader import image_from_bytes, load_image
from engine.outputs import get_output
from engine.pdf_reader import PDF_INFO_KEY, PDF_PAGES_KEY
from runners.local_runner import LocalRunner

pytest.importorskip("pypdfium2")


def make_pdf(pages=3, size=(300, 400)) -> bytes:
    colors = [(240, 200, 200), (200, 240, 200), (200, 200, 240)]
    sheets = [Image.new("RGB", size, colors[i % 3]) for i in range(pages)]
    buffer = io.BytesIO()
    sheets[0].save(buffer, "PDF", save_all=True, append_images=sheets[1:])
    return buffer.getvalue()


def near(pixel, expected, tolerance=2):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, expected))


@pytest.fixture(scope="module")
def engine():
    return Engine(device="cpu")


@pytest.fixture
def pdf_path(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(make_pdf())
    return path


class FakeView:
    def __init__(self):
        self.status, self.errors, self.shown = "", [], None

    def show_image(self, image): self.shown = image
    def set_busy(self, *a): pass
    def set_can_undo(self, *a): pass
    def set_status(self, text): self.status = text
    def show_error(self, text): self.errors.append(text)
    def after(self, ms, fn): pass


# ---- the bug that was reported: a PDF could not be opened -------------------------------------
def test_a_pdf_opens_as_its_first_page(pdf_path):
    image = load_image(pdf_path)
    assert near(image.getpixel((5, 5)), (240, 200, 200)) and image.info[PDF_PAGES_KEY] == 3
    assert image.info[PDF_INFO_KEY] == str(pdf_path)


def test_pdf_bytes_open_too_and_a_renamed_pdf_is_still_a_pdf(tmp_path):
    assert image_from_bytes(make_pdf()).info[PDF_PAGES_KEY] == 3
    sneaky = tmp_path / "scan.png"                       # a PDF with the wrong extension
    sneaky.write_bytes(make_pdf(pages=2))
    assert load_image(sneaky).info[PDF_PAGES_KEY] == 2


def test_ordinary_images_still_open(tmp_path):
    Image.new("RGB", (20, 10), "blue").save(tmp_path / "a.png")
    assert load_image(tmp_path / "a.png").size == (20, 10)


def test_a_damaged_pdf_gives_a_readable_error():
    with pytest.raises(EngineError, match="PDF"):
        image_from_bytes(b"%PDF-1.4 nothing useful in here")


# ---- PDF to Images ---------------------------------------------------------------------------
def test_pdf_to_images_layouts(engine, pdf_path):
    page = load_image(pdf_path)
    one = engine.run("pdf_to_images", page, {"layout": "One page", "page": 3, "dpi": 72})
    assert one.size == (300, 400) and near(one.getpixel((5, 5)), (200, 200, 240))
    stacked = engine.run("pdf_to_images", page, {"layout": "All pages (stacked)", "dpi": 72})
    assert stacked.height > 1200 and stacked.width == 300
    grid = engine.run("pdf_to_images", page, {"layout": "All pages (grid)", "dpi": 72, "columns": 2})
    assert grid.width > 600


def test_pdf_to_images_without_a_pdf_says_what_to_do(engine):
    with pytest.raises(EngineError, match="Open a PDF"):
        engine.run("pdf_to_images", Image.new("RGB", (10, 10)), {})


# ---- Image to PDF ----------------------------------------------------------------------------
def test_image_to_pdf_makes_a_valid_a4_page(engine):
    import pypdfium2 as pdfium

    result = engine.run("img2pdf", Image.new("RGB", (1600, 900), (30, 120, 200)), {})
    file = get_output(result)
    assert file.extension == "pdf" and file.data.startswith(b"%PDF-")
    document = pdfium.PdfDocument(file.data)
    width, height = document[0].get_size()
    assert len(document) == 1 and abs(width - 841.9) < 1 and abs(height - 595.3) < 1   # auto = landscape


def test_image_to_pdf_options(engine):
    photo = Image.new("RGB", (900, 1600), "green")
    assert engine.run("img2pdf", photo, {"page": "Fit to image"}).size == (900, 1600)
    portrait = engine.run("img2pdf", photo, {"orientation": "Landscape"})
    assert portrait.width > portrait.height                                            # forced landscape
    small = get_output(engine.run("img2pdf", photo, {"quality": "Draft (small file)"}))
    big = get_output(engine.run("img2pdf", photo, {"quality": "High (sharp print)"}))
    assert len(small.data) < len(big.data)


def test_image_to_pdf_flattens_transparency_onto_white(engine):
    clear = Image.new("RGBA", (100, 100), (255, 0, 0, 0))
    result = engine.run("img2pdf", clear, {"page": "Fit to image"})
    assert result.getpixel((50, 50)) == (255, 255, 255)


# ---- the desktop controller --------------------------------------------------------------------
def test_controller_opens_a_pdf_and_keeps_it_for_later_tools(engine, pdf_path):
    view = FakeView()
    controller = EditorController(LocalRunner(engine), view)
    controller.open_image(str(pdf_path))
    assert view.errors == [] and "3 page" in view.status

    # some tools return a brand-new image that forgot the PDF; the controller hands it back
    controller.image = Image.new("RGB", (50, 50))
    assert PDF_INFO_KEY not in controller.image.info
    assert PDF_INFO_KEY in controller._with_pdf(controller.image).info


def test_controller_saves_the_pdf_a_tool_made(engine, tmp_path):
    view = FakeView()
    controller = EditorController(LocalRunner(engine), view)
    controller.original = controller.image = Image.new("RGB", (400, 300), "red")

    target = tmp_path / "out.pdf"
    controller.save_image(str(target))
    assert view.errors and not target.exists()                    # no PDF yet: a clear message, no junk file

    controller.image = engine.run("img2pdf", controller.image, {})
    assert controller.document().extension == "pdf"
    controller.save_image(str(target))
    assert target.read_bytes().startswith(b"%PDF-")
    controller.save_image(str(tmp_path / "preview.png"))            # the preview can still be saved as an image
    assert Image.open(tmp_path / "preview.png").width > 0


def test_an_edit_after_image_to_pdf_does_not_keep_the_old_pdf(engine):
    made = engine.run("img2pdf", Image.new("RGB", (300, 200), "red"), {"page": "Fit to image"})
    assert get_output(made) is not None
    edited = engine.run("blur", made, {"mode": "whole", "strength": 3})
    assert get_output(edited) is None           # the old PDF has no blur in it, so it must not be offered
