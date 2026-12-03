# EcoBuild — Business Model Canvas (BMC) Deliverables

## 1. Design Overview

This folder contains the final, presentation-ready **Business Model Canvas (BMC)** visual and supporting exports for the **EcoBuild** Final Year Project (FYP) — a consumer-focused, pre-purchase PC-building decision-support platform tailored to the Malaysian market.

- **Visual Style:** Strictly monochrome black and white (`#000000` ink on `#FFFFFF` background) with no accent colors, gradients, shadows, textures, emojis, or decorative graphics.
- **Typography:** Clean sans-serif typography (`Arial, Helvetica, sans-serif` in SVG; embedded TrueType Arial via `pdf.fonttype = 42` in PDF), structured with bold numbered block headings, hairline dividers, and concise bullet points.
- **Aspect Ratio & Dimensions:**
  - Logical canvas: **16:9 widescreen landscape** (`1920 × 1080` SVG units)
  - PDF output: **16.0 in × 9.0 in** (`1152 pt × 648 pt`) landscape vector document
  - PNG output: **3840 × 2160 px** (`16.0 in × 9.0 in` at `240 DPI`) high-resolution raster slide image

---

## 2. Standard Nine-Block BMC Arrangement

The layout follows the conventional nine-block Business Model Canvas structure popularized by Alexander Osterwalder and Yves Pigneur:

| Position | Block Heading | Role in Canvas |
|---|---|---|
| Far Left (Full Upper/Middle Height) | **1. KEY PARTNERS** | Potential external data sources and ecosystem partners *(explicitly framed as non-binding potential partners)* |
| Upper Middle-Left | **2. KEY ACTIVITIES** | Ongoing engineering, catalog/compatibility maintenance, pricing updates, benchmark research, and community work |
| Lower Middle-Left | **3. KEY RESOURCES** | Web application, hardware database, compatibility rules, FPS/thermal prediction engines, pricing data, and infrastructure |
| Centre (Full Upper/Middle Height, Inset Double Frame) | **4. VALUE PROPOSITIONS** | Central focal block highlighting EcoBuild's core pre-purchase decision-support capabilities |
| Upper Middle-Right | **5. CUSTOMER RELATIONSHIPS** | Self-service configuration workflows, build sharing, feedback loops, guidance, and planned community direction |
| Lower Middle-Right | **6. CHANNELS** | Web app, search engines, social platforms, PC-building forums/communities, and educational content |
| Far Right (Full Upper/Middle Height) | **7. CUSTOMER SEGMENTS** | Primary segments (first-time builders, gaming enthusiasts) and additional segments (budget-conscious users, upgraders) |
| Bottom-Left (50% Width) | **8. COST STRUCTURE** | Infrastructure, database/storage, software maintenance, hardware validation, benchmark research, and outreach costs |
| Bottom-Right (50% Width) | **9. REVENUE STREAMS** | Explicitly marked **Undecided / To be determined**, separating current non-monetized status from prospective options |

To emphasize **4. VALUE PROPOSITIONS** within strict black-and-white minimalism, the central column is slightly wider (`424 px` vs `348–352 px`), enclosed with a heavier outer stroke plus a crisp `5 px` inset double hairline frame and double heading underline.

---

## 3. Deliverable Files

| File | Format | Dimensions / Size Notes | Intended Use |
|---|---|---|---|
| `EcoBuild_BMC.svg` | W3C SVG 1.1 (`#000000` / `#FFFFFF`, grouped `<text>` layers) | `1920 × 1080` px (`viewBox="0 0 1920 1080"`) | Editable vector source for Inkscape, Illustrator, Figma, or browser inspection |
| `EcoBuild_BMC.pdf` | Vector PDF (`pdf.fonttype = 42`) | `16.0 × 9.0 in` (`1152 × 648 pt`) landscape | Academic FYP report insertion, printing, and high-DPI slide review |
| `EcoBuild_BMC.png` | Monochrome RGB PNG | `3840 × 2160` px (`240 DPI`) | PowerPoint / Google Slides presentation decks (`16:9`) |
| `EcoBuild_BMC_README.md` | Markdown | — | Design overview, layout guide, file inventory, and scope notes |

---

## 4. Known Scope & Technical Limitations

1. **Pre-Purchase Estimation & Prospective Business Framing:** Performance (FPS) and thermal outputs represent estimates rather than guaranteed real-world measurements. Listed partnerships, community discussions, and revenue streams reflect potential or intended directions rather than active commercial agreements or current income.
2. **Cross-Platform Font Substitution in SVG:** `EcoBuild_BMC.svg` references `Arial, Helvetica, sans-serif` as editable `<text>` elements rather than converting glyphs to outlined `<path>` geometry. On macOS or Linux systems lacking Microsoft Core Fonts (`Arial`), an SVG viewer will substitute `Helvetica` or its default sans-serif face, which can introduce minor line-width differences relative to the Windows-rendered `EcoBuild_BMC.pdf` and `EcoBuild_BMC.png`.
3. **Antialiased Raster Pixels in PNG:** While the palette and all structural elements in `EcoBuild_BMC.png` contain zero color tint (`R == G == B` for every pixel on a pure `#FFFFFF` background), antialiasing along curved font edges produces intermediate grayscale edge pixels rather than binary 1-bit dithering so text stays smooth in slide decks.
4. **Deterministic Export Pipeline:** `EcoBuild_BMC.svg` and the Matplotlib `PDF`/`PNG` outputs were generated simultaneously from identical measured wrapping coordinates to preserve layout parity without modifying any existing project dependencies.
