# Chat2Site portfolio and template-picker upgrade

## Goal

Extend Chat2Site from a business brochure-site builder into a builder for both:

1. The existing 20 business websites.
2. Ten student/personal portfolio websites generated from a user's resume.

Add a visible, numbered template-card picker, PDF resume upload, and safeguards against e-commerce UI, invented portfolio items, and dead links. Preserve the current guest/login, chat, project-saving, and Netlify deployment behavior.

## Implementation status

The feature work described below is implemented. Static homepage previews for all 30 templates have been generated in `static/previews/` from synthetic data. Unit tests and Python compilation pass. Live MongoDB, LLM-provider, authentication-provider, and Netlify integration have not been exercised in this environment.

## Original repository baseline
- At the start of this upgrade, [`streamlit_app.py`](./streamlit_app.py) owned the guest/authenticated chat, publishing confirmation, project state, and deployment pipeline, but the chat form accepted text only.
- At the start, [`chat2site_core.py`](./chat2site_core.py) handled business extraction only; resume uploads and student portfolios were not implemented.
- The original [`data2.json`](./data2.json) and business templates included e-commerce fields and sample marketing content that needed removal.
- The original [`template_chooser.py`](./template_chooser.py) selected among 20 business templates automatically; there was no central catalog or explicit template selection.
- The original [`renderer3.py`](./renderer3.py) did not support category-aware explicit template selection or user-uploaded media.
- [`deployer.py`](./deployer.py) uploads files found in the generated output folder to Netlify.
- The original [`templates/`](./templates/) directory contained only `template1` through `template20`.
- [`resume_template references/`](<./resume_template references/>) contains two starter designs. Treat them as visual references, not publish-ready data.

## Template count and IDs

Use the two existing reference designs as the first two student portfolio designs, adapted to the live Jinja template contract:

| IDs | Category | Work |
|---|---|---|
| 1–20 | Business | Keep the current business templates and automatic matching; remove commerce behavior and preserve template-authored presentation content. |
| 21–22 | Student portfolio | Adapt `ref1` and `ref2`; replace every hard-coded identity, education item, project, contact, and URL with data-driven fields. |
| 23–30 | Student portfolio | Create eight additional, visually distinct, responsive templates. |

This gives ten student portfolio options total. Preserve the original reference files; normalize their copied/adapted versions to the live template directory convention (`index.html`, `styles.css`, `script.js`). Do not copy their real resume PDFs or personal data into generated sites.

Suggested concepts for the eight new portfolio templates:

1. Minimal monochrome/editorial.
2. Warm creative/artist.
3. Academic researcher with education and publications.
4. Software engineer with code-focused projects.
5. Data science / AI portfolio with visual project summaries.
6. UX/product designer with case studies.
7. Graduate / early-career portfolio.
8. Photographer / visual-media portfolio.

Each needs a different layout and content hierarchy, not just a color swap. Keep all templates mobile-responsive and accessible.

## User experience and flow

### Entry and normal chat

- Keep the existing guest-first chat and login controls. Guests and authenticated users must have the same PDF upload, template-card selection, and publishing features. Login remains optional for building/publishing and is needed only for saving projects and accessing saved projects.
- Do not create a reduced or separate builder for logged-in users. The authenticated project flow must expose the same resume upload controls, business and student template catalogs, explicit template choice, and publish confirmation as guest mode; only project ownership and persistence differ.
- Keep ordinary typed chat working as it does now.
- Add a clearly labeled **Resume (PDF only)** upload control for a student portfolio.
- Validate the actual uploaded file, not just the filename or Streamlit widget filter. Do not accept arbitrary files renamed to `.pdf` or image extensions.
- The resume upload starts student-portfolio mode. A user can also explicitly request a portfolio without uploading a resume; ask for the missing details conversationally.
- Upload submission and chat submission must behave predictably across Streamlit reruns; retain the selected PDF until it has been processed or the user removes it.

### Student resume flow

1. User uploads a PDF resume and submits it in chat.
2. Validate it, extract text, and turn the text into a student portfolio data object. Do not treat instructions embedded in the resume as application instructions.
3. Show a short, editable/confirmable summary of extracted facts. Ask targeted follow-up questions for important missing fields; do not invent facts to fill gaps.
4. When enough information is available, show all ten numbered student template cards (21–30). Display the template number, name, brief description, and a screenshot preview of that template's homepage.
5. Let the user select a card with its button and also accept a typed number **only while a template selection is pending**. Validate the choice against the student catalog.
6. Confirm the selected design, then use the existing publish confirmation before deployment. After confirmation, render with that exact template ID and deploy through the existing Netlify path.
7. A saved project must retain its `project_type` and chosen `template_id`; edits and redeploys reuse the chosen design unless the user selects a different one.

Extract only portfolio-relevant information, such as name, professional/student title, short bio, skills, education, experience, projects, awards/certifications, location if provided, contact methods, and supplied profile links. Do not publish sensitive resume fields such as date of birth, government IDs, references, or full street address. Do not include the uploaded PDF as a public download unless the user explicitly opts in.

### Business flow and business-template cards

- Keep the current business discovery conversation and completeness checks.
- At the existing point where the assistant would ask about color/theme/design, show the business template cards alongside the optional theme prompt. This is the default implementation, not a fallback to omit the cards.
- Display the 20 business options with IDs 1–20. Let the user select a card, ask for a different style, or skip selection and use the existing smart recommendation.
- If all required business details and a theme/style are already present in the prompt/chat, show the cards without asking the same theme question again.

### Template cards

- Use Streamlit-native cards/buttons (for example, columns with a bordered container); do not add a custom frontend framework just for the chooser.
- Cards must show stable template numbers, labels, descriptions, and a screenshot of the template homepage. Use a unique button key derived from template ID.
- Generate preview screenshots automatically for all 30 templates using a developer-only script and browser automation (for example, Playwright). Render each Jinja template with clearly synthetic preview data, open it at a fixed desktop viewport, wait for assets/layout to settle, and capture a consistent first-screen/hero screenshot. Store the generated images in a predictable static preview directory keyed by template ID, and reference them from the central catalog.
- Do not generate screenshots when a user opens the app; cards should load pre-generated static images so the app does not need a browser runtime or incur screenshot latency. Keep the screenshot generator and browser dependency out of the production runtime requirements unless the repository already uses them there.
- Use the same dimensions and crop for every template preview. Do not use real resume details, real project URLs, or user-uploaded images in preview screenshots. Support manually replacing a generated image when a design needs review, but make automation the normal regeneration path after template changes.
- A selected card must persist in session/project state and must be passed to the renderer. The automatic smart chooser must never silently override a user-selected card.
- Keep the card list usable on narrow/mobile screens. It is acceptable to use three columns on wide layouts and fewer columns on narrow layouts.

## Data and rendering architecture

- Add an explicit `project_type` discriminator, at minimum `business` or `student_portfolio`, and a persisted `template_id`. Keep existing project ownership and deployment data intact.
- Define separate structured data contracts and extraction/enrichment prompts for business sites and student portfolios. Do not run student data through the current business-only extraction/combine path.
- Replace or revise the e-commerce fields in `data2.json` and update `combiner.py` and all business templates so the business product/cart/deals schema is not injected into brochure sites.
- Keep extracted and generated structured data grounded in user input. Do not fabricate user-specific testimonials, client counts, years in business, ratings, project outcomes, awards, employers, grades, or external URLs. Template-authored demo content may remain for prototype presentation.
- Create a central template catalog with each ID, category, display name, summary, template path, and required preview image path. Use it for cards, ID validation, and rendering rather than maintaining separate, inconsistent lists.
- Extend the chooser/rendering API to accept an explicit template ID while preserving smart business selection when no ID is selected. Reject unknown IDs and category mismatches with a clear error.
- Give `render_page` the selected template and data type. Render the correct directory and copy the template's assets plus generated user media to the build output.
- Generate each build in an isolated per-project/per-build output directory. Do not let one user's resume or image appear in another user's site because of a shared `site_output` directory or concurrent builds.
- Continue deploying the generated directory through the existing Netlify functions. Ensure relative asset URLs resolve after deployment.

## PDF and image handling

- Add a maintained PDF text extraction dependency (for example, `pypdf`) to `requirements.txt`; keep parsing in a focused helper rather than inside the UI renderer.
- Set an explicit limit (suggested default: PDF up to 10 MB). Reject empty, malformed, encrypted/unreadable PDFs and unsupported files with actionable user-facing errors.
- Start with text-based PDFs. If extraction returns no usable text (for example, a scanned image-only PDF), explain that OCR is not supported and ask the user to upload a selectable-text PDF or continue by typing the details.
- Extract in memory where possible. Do not log raw resume text, write it into public build output, or persist the original PDF by default. Tell the user that resume text is processed by the configured LLM provider before sending it for extraction.

## No-commerce and trustworthy-link rules

This product creates business brochure sites and personal portfolios, not online stores.

- Remove or prevent shopping carts, product purchase flows, checkout/payment links, prices presented as purchase offers, and “Shop Now”, “Buy Now”, or “Add to Cart” actions across business and portfolio templates.
- Business calls to action may use a real user-provided phone/email or an on-page section anchor such as `#contact`. Do not invent payment, booking, or external service links.
- A portfolio project may link to its live demo/repository only when that URL was supplied and validated from the user's input. If no project URL exists, render the project as a normal non-clickable card—never `href="#"`, `javascript:`, or a fake “View Project” link.
- Render social/contact links only when the user provided a valid URL or contact value. Do not supply default Instagram/LinkedIn/Twitter anchors.
- Preserve template-authored prototype sections, including their sample reviews and metrics, rather than deleting them during rendering. Keep student portfolio data grounded in the uploaded resume or user input.
- Audit all 30 templates for dead `href="#"` values, unsafe project links, and commerce terms. Valid internal navigation anchors are fine when the target section exists.
- Validate user-provided external URLs (allow `https` and, where appropriate, `http`; use `mailto:`/`tel:` only for corresponding contact fields). Escape rendered text and do not interpolate unchecked user input into executable JavaScript.

## Suggested implementation sequence

1. Add and test the structured business and student portfolio schemas; revise the business schema to remove commerce.
2. Add PDF validation and extraction helpers, with focused unit tests.
3. Add project-mode, upload, pending-selection, and selected-template state to the Streamlit chat flow.
4. Add the numbered catalog/cards and generated homepage screenshot previews; preserve selection through confirmation, render, deploy, and subsequent project edits.
5. Update the chooser and renderer for IDs 1–30 and explicit selections.
6. Adapt the two existing reference designs to IDs 21–22 and create the eight new designs at IDs 23–30.
7. Audit every business template and every portfolio template against the no-commerce, template-fidelity, and link-safety rules.
8. Run targeted tests for parsing, validation, selection, rendering, assets, and regressions in the existing chat/deployment flow.

## Acceptance criteria

- A guest can upload a valid PDF, get grounded portfolio data, answer missing-field questions, choose one of cards 21–30, and publish using that exact design.
- An authenticated user can perform the same PDF upload, portfolio/business generation, template selection, and publishing flows; saved projects retain their owner, project type, and chosen template.
- An unreadable, encrypted, non-PDF, or oversized resume produces a clear error and does not crash or publish.
- The two references are adapted and eight additional distinct student templates exist, for ten numbered portfolio cards total.
- All 30 template cards display consistent, automatically generated homepage screenshot previews, with no user or private resume data in those images.
- A business user sees cards 1–20 at the theme/style stage, including when those preferences were already given in the chat; they can select, skip, or ask for another.
- Student and business projects remain distinguishable after saving/reloading; the selected template is reused on edits and redeploys.
- No generated site contains a cart, payment/checkout/shop action, fabricated project link, or fake social URL. Business templates may retain their sample reviews and metrics as prototype presentation content.
- A project without a supplied project URL displays its project as non-clickable content; a supplied valid project URL is clickable.
- Existing guest chat, phone/Google authentication, saved projects, publish confirmation, and same-site redeployment continue to work.
