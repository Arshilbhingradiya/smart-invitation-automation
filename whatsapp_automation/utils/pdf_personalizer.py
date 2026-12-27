"""
PDF personalization utilities for WhatsApp Automation.

This module creates recipient-specific PDF files from a common PDF
template.

Important design rules:

1. The original uploaded PDF is never modified.
2. PDF images and background graphics are preserved.
3. Placeholder text is removed using transparent redaction.
4. Overlapping duplicate/fallback text layers are removed as well.
5. Recipient values are inserted at the original placeholder position.
6. The original PDF filename is preserved unless filename
   personalization is explicitly enabled by the caller.
7. The function supports placeholders such as:

       {{Name}}
       {{Phone}}
       {{Event Date}}
       {{Venue}}

   Dynamic values are read from the recipient's CSV data.
"""

import json
import os
import re
import tempfile
import html
import fitz


# ---------------------------------------------------------------------------
# Placeholder pattern
# ---------------------------------------------------------------------------

PLACEHOLDER_PATTERN = re.compile(
    r"\{\{\s*([^{}]+?)\s*\}\}"
)


# ---------------------------------------------------------------------------
# Filename helper
# ---------------------------------------------------------------------------

def sanitize_filename(filename):
    """
    Return a filesystem-safe filename.

    Windows does not allow characters such as:

        < > : " / \ | ? *

    in filenames.

    :param filename: Filename supplied by the user.
    :return: Sanitized filename.
    """

    filename = str(
        filename or ""
    ).strip()

    filename = os.path.basename(
        filename
    )

    filename = re.sub(
        r'[<>:"/\\|?*]',
        "_",
        filename,
    )

    filename = filename.rstrip(
        ". "
    )

    if not filename:
        filename = "document.pdf"

    return filename


# ---------------------------------------------------------------------------
# Recipient data
# ---------------------------------------------------------------------------

def load_recipient_values(recipient):
    """
    Build a dictionary containing all values available for a recipient.

    Standard fields:

        name
        phone

    Dynamic CSV columns are also added.

    Example CSV:

        Name,Phone,Event Date,Venue

    gives:

        name
        phone
        event date
        venue
    """

    values = {
        "name": recipient.name or "",
        "phone": recipient.phone or "",
    }

    dynamic_data = {}

    try:
        dynamic_data = json.loads(
            recipient.dynamic_data or "{}"
        )
    except (
        json.JSONDecodeError,
        TypeError,
        ValueError,
    ):
        dynamic_data = {}

    if not isinstance(
        dynamic_data,
        dict,
    ):
        dynamic_data = {}

    for key, value in dynamic_data.items():

        normalized_key = (
            str(key)
            .strip()
            .lower()
        )

        values[normalized_key] = (
            ""
            if value is None
            else str(value)
        )

    return values


def get_placeholder_value(
    placeholder,
    values,
):
    """
    Return the value belonging to a PDF placeholder.

    Matching is case-insensitive.

    Example:

        {{Name}}

    matches:

        name
    """

    key = (
        str(placeholder or "")
        .strip()
        .lower()
    )

    return values.get(
        key,
        "",
    )


# ---------------------------------------------------------------------------
# Font handling
# ---------------------------------------------------------------------------

def _is_gujarati(text):
    """
    Return True when the text contains Gujarati characters.
    """

    return any(
        "\u0A80"
        <= character
        <= "\u0AFF"
        for character in str(
            text or ""
        )
    )


def _is_devanagari(text):
    """
    Return True when the text contains Devanagari characters.
    """

    return any(
        "\u0900"
        <= character
        <= "\u097F"
        for character in str(
            text or ""
        )
    )


def _find_windows_font(
    candidates,
):
    """
    Return the first existing Windows font from the supplied list.
    """

    for font_path in candidates:

        if os.path.exists(
            font_path
        ):
            return font_path

    return None


def get_replacement_font(
    text,
):
    """
    Select a Windows font suitable for the recipient value.

    English / Latin text:
        Arial

    Gujarati / Devanagari:
        Nirmala UI

    This avoids using the embedded CanvaSans font from the PDF because
    that font can contain a subset/encoding which is unsuitable for
    inserting new arbitrary text.
    """

    text = str(
        text or ""
    )

    if (
        _is_gujarati(text)
        or _is_devanagari(text)
    ):

        font = _find_windows_font(
            [
                r"C:\Windows\Fonts\Nirmala.ttf",
                r"C:\Windows\Fonts\NirmalaUI.ttf",
            ]
        )

        if font:
            return font

    font = _find_windows_font(
        [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\Arial.ttf",
        ]
    )

    if font:
        return font

    # Fallback.
    font = _find_windows_font(
        [
            r"C:\Windows\Fonts\calibri.ttf",
            r"C:\Windows\Fonts\Calibri.ttf",
        ]
    )

    return font


# ---------------------------------------------------------------------------
# PDF text information
# ---------------------------------------------------------------------------

def _get_text_color(
    span,
):
    """
    Convert PyMuPDF's integer text color to an RGB tuple.
    """

    color = int(
        span.get(
            "color",
            0,
        )
    )

    red = (
        color >> 16
    ) & 255

    green = (
        color >> 8
    ) & 255

    blue = (
        color
    ) & 255

    return (
        red / 255.0,
        green / 255.0,
        blue / 255.0,
    )


def _find_placeholder_occurrences(
    page,
):
    """
    Find every placeholder on a PDF page.

    Returns information about:

        - placeholder text
        - placeholder key
        - exact PDF rectangle
        - original text span
    """

    occurrences = []

    text_dict = page.get_text(
        "dict"
    )

    for block in text_dict.get(
        "blocks",
        [],
    ):

        if block.get(
            "type"
        ) != 0:
            continue

        for line in block.get(
            "lines",
            [],
        ):

            for span in line.get(
                "spans",
                [],
            ):

                text = span.get(
                    "text",
                    "",
                )

                if "{{" not in text:
                    continue

                matches = list(
                    PLACEHOLDER_PATTERN.finditer(
                        text
                    )
                )

                if not matches:
                    continue

                for match in matches:

                    placeholder = (
                        match.group(
                            0
                        )
                    )

                    key = (
                        match.group(
                            1
                        )
                        .strip()
                        .lower()
                    )

                    rectangles = (
                        page.search_for(
                            placeholder
                        )
                    )

                    if not rectangles:
                        continue

                    occurrences.append(
                        {
                            "placeholder": placeholder,
                            "key": key,
                            "rect": rectangles[0],
                            "span": span,
                        }
                    )

    return occurrences


# ---------------------------------------------------------------------------
# Transparent redaction
# ---------------------------------------------------------------------------

def _add_redaction(
    page,
    rect,
):
    """
    Add a transparent redaction annotation.

    IMPORTANT:

    fill=None means we do NOT paint a white rectangle.

    This is what preserves the Canva background.
    """

    page.add_redact_annot(
        rect,
        fill=None,
        cross_out=False,
    )


def _apply_redactions(
    page,
):
    """
    Remove text affected by redaction annotations.

    Images and vector graphics are explicitly preserved.

    This is important for Canva-generated PDFs because the invitation
    background can contain images and vector artwork.
    """

    page.apply_redactions(
        images=fitz.PDF_REDACT_IMAGE_NONE,
        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
        text=fitz.PDF_REDACT_TEXT_REMOVE,
    )


# ---------------------------------------------------------------------------
# Text sizing
# ---------------------------------------------------------------------------

def _fit_font_size(
    font,
    text,
    starting_size,
    maximum_width,
):
    """
    Reduce the font size until the replacement fits inside the
    placeholder's original width.

    The original font size is used first.

    It is reduced only when the recipient value is longer.
    """

    size = float(
        starting_size or 12
    )

    minimum_size = 5.0

    while size > minimum_size:

        try:
            text_width = font.text_length(
                text,
                fontsize=size,
            )
        except Exception:
            return size

        if (
            text_width
            <= maximum_width
        ):
            return size

        size *= 0.90

    return minimum_size


# ---------------------------------------------------------------------------
# Replacement insertion
# ---------------------------------------------------------------------------

def _insert_replacement(
    page,
    rect,
    span,
    value,
):
    """
    Insert recipient text into the original placeholder position.

    Normal Latin text can be inserted directly into the PDF.

    Gujarati and Devanagari text are inserted using PyMuPDF's HTML
    rendering engine because it performs proper Unicode text shaping.

    This is important for names such as:

        જય જાગાણી
        राहुल शर्मा

    Using page.insert_text() directly can produce broken glyphs or
    square boxes for complex scripts.
    """

    value = str(
        value or ""
    ).strip()

    if not value:
        return

    # -------------------------------------------------------------
    # ORIGINAL TEXT PROPERTIES
    # -------------------------------------------------------------

    original_size = float(
        span.get(
            "size",
            12,
        )
    )

    color = _get_text_color(
        span
    )

    red = int(
        color[0] * 255
    )

    green = int(
        color[1] * 255
    )

    blue = int(
        color[2] * 255
    )

    color_css = (
        f"rgb({red}, {green}, {blue})"
    )

    # -------------------------------------------------------------
    # DETECT COMPLEX SCRIPT
    # -------------------------------------------------------------

    is_complex_script = (
        _is_gujarati(value)
        or _is_devanagari(value)
    )

    # -------------------------------------------------------------
    # COMPLEX SCRIPT
    #
    # Gujarati / Devanagari must use the HTML rendering engine.
    # -------------------------------------------------------------

    if is_complex_script:

        escaped_value = html.escape(
            value
        )

        html_content = (
            f'<div>{escaped_value}</div>'
        )

        css = f"""
            div {{
                font-family: "Nirmala UI";
                font-size: {original_size}pt;
                color: {color_css};
                text-align: center;
                line-height: 1;
                white-space: nowrap;
            }}
        """

        # Slightly enlarge the box vertically so that the
        # Nirmala UI glyphs have enough room.
        html_rect = fitz.Rect(
            rect.x0,
            rect.y0 - 2,
            rect.x1,
            rect.y1 + 4,
        )

        try:

            result = page.insert_htmlbox(
                html_rect,
                html_content,
                css=css,
                scale_low=0.50,
            )

            # PyMuPDF returns a tuple containing information about
            # the HTML insertion. If the text could not be fitted,
            # report the error instead of silently producing a bad PDF.
            if isinstance(
                result,
                tuple,
            ):

                scale = result[0]

                if scale == -1:
                    raise RuntimeError(
                        "Gujarati/Unicode text could not "
                        "fit inside the PDF placeholder."
                    )

            return

        except Exception as error:

            raise RuntimeError(
                "Could not render Gujarati/Unicode "
                f"recipient name '{value}' in PDF: "
                f"{error}"
            ) from error

    # -------------------------------------------------------------
    # NORMAL LATIN TEXT
    #
    # Existing behavior is retained for English names, dates, etc.
    # -------------------------------------------------------------

    font_path = get_replacement_font(
        value
    )

    if not font_path:
        raise RuntimeError(
            "Could not find a suitable Windows font "
            "for PDF personalization."
        )

    font = fitz.Font(
        fontfile=font_path
    )

    available_width = rect.width

    font_size = _fit_font_size(
        font=font,
        text=value,
        starting_size=original_size,
        maximum_width=available_width,
    )

    text_width = font.text_length(
        value,
        fontsize=font_size,
    )

    x = (
        rect.x0
        + max(
            0,
            (
                available_width
                - text_width
            )
            / 2,
        )
    )

    origin = span.get(
        "origin",
        (
            rect.x0,
            rect.y1,
        ),
    )

    y = origin[1]

    font_name = (
        "WhatsAppReplacementFont"
    )

    page.insert_font(
        fontname=font_name,
        fontfile=font_path,
    )

    page.insert_text(
        (
            x,
            y,
        ),
        value,
        fontname=font_name,
        fontsize=font_size,
        color=color,
    )
# ---------------------------------------------------------------------------
# Main PDF personalization
# ---------------------------------------------------------------------------

def create_personalized_pdf(
    source_pdf_path,
    recipient,
):
    """
    Create a personalized PDF for one campaign recipient.

    The source PDF is opened read-only from the application's point of
    view and a completely new temporary PDF is produced.

    Example:

        Canva PDF:

            {{Name}}

        Recipient:

            Rahul Patel

        Result:

            Rahul Patel

    Any overlapping fallback text such as:

        ?? ??????
        sajode

    is removed together with the placeholder.
    """

    if not source_pdf_path:
        raise ValueError(
            "Source PDF path is required."
        )

    if not os.path.exists(
        source_pdf_path
    ):
        raise FileNotFoundError(
            f"PDF file not found: "
            f"{source_pdf_path}"
        )

    if not source_pdf_path.lower().endswith(
        ".pdf"
    ):
        raise ValueError(
            "PDF personalization supports only PDF files."
        )

    values = load_recipient_values(
        recipient
    )

    document = fitz.open(
        source_pdf_path
    )

    replacements = []

    try:

        # ==============================================================
        # PASS 1
        #
        # Find all placeholders.
        # ==============================================================
        for page_number in range(
            len(document)
        ):

            page = document[
                page_number
            ]

            occurrences = (
                _find_placeholder_occurrences(
                    page
                )
            )

            for occurrence in occurrences:

                key = occurrence[
                    "key"
                ]

                # Only process placeholders for
                # which the recipient has data.
                if key not in values:
                    continue

                rect = occurrence[
                    "rect"
                ]

                span = occurrence[
                    "span"
                ]

                value = values.get(
                    key,
                    "",
                )

                replacements.append(
                    {
                        "page": page_number,
                        "rect": rect,
                        "span": span,
                        "value": value,
                        "placeholder": occurrence[
                            "placeholder"
                        ],
                    }
                )

                # ------------------------------------------------------
                # IMPORTANT:
                #
                # The uploaded Canva PDF contains duplicate/fallback
                # text layers.
                #
                # Example:
                #
                #     {{Name}}
                #     ?? ??????
                #
                # and:
                #
                #     {{05-12-2026}}
                #     sajode
                #
                # The transparent redaction removes both layers
                # without painting over the background.
                # ------------------------------------------------------

                _add_redaction(
                    page,
                    rect,
                )

        if not replacements:

            raise ValueError(
                "No matching placeholders were found "
                "in the uploaded PDF."
            )

        # ==============================================================
        # PASS 2
        #
        # Apply the transparent redactions.
        # ==============================================================
        pages = sorted(
            {
                item["page"]
                for item in replacements
            }
        )

        for page_number in pages:

            page = document[
                page_number
            ]

            _apply_redactions(
                page
            )

        # ==============================================================
        # PASS 3
        #
        # Insert recipient values.
        # ==============================================================

        for item in replacements:

            page = document[
                item["page"]
            ]

            _insert_replacement(
                page=page,
                rect=item["rect"],
                span=item["span"],
                value=item["value"],
            )

        # ==============================================================
        # Save as a new temporary PDF.
        # ==============================================================

        file_descriptor, output_path = (
            tempfile.mkstemp(
                prefix=(
                    "odoo_whatsapp_personalized_"
                ),
                suffix=".pdf",
            )
        )

        os.close(
            file_descriptor
        )

        document.save(
            output_path,
            garbage=4,
            deflate=True,
        )

        return output_path

    finally:

        document.close()


# ---------------------------------------------------------------------------
# Public function used by whatsapp_campaign.py
# ---------------------------------------------------------------------------

def create_recipient_pdf(
    source_pdf_path,
    recipient,
    personalize,
):
    """
    Return the correct PDF path for a campaign recipient.

    When personalization is disabled:

        The original PDF is returned unchanged.

    When personalization is enabled:

        A new personalized PDF is generated.

    This keeps the existing attachment functionality intact.
    """

    if not personalize:
        return source_pdf_path

    return create_personalized_pdf(
        source_pdf_path,
        recipient,
    )