"""Custom tools for the Outreach 806 crew.

Each tool has a Pydantic input schema and a stub ``_run()`` method.
Replace the TODO bodies with real integrations (APIs, SMTP, etc.).
"""

from enum import Enum
from typing import Optional, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------

class ExperienceLevel(str, Enum):
    """Jobright experience-level filter options."""

    INTERN_NEW_GRAD = "Intern/New Grad"
    ENTRY_LEVEL = "Entry Level"
    MID_LEVEL = "Mid Level"
    SENIOR_LEVEL = "Senior Level"
    LEAD_STAFF = "Lead/Staff"
    DIRECTOR_EXECUTIVE = "Director/Executive"


class JobType(str, Enum):
    """Jobright job-type filter options."""

    FULL_TIME = "Full-time"
    CONTRACT = "Contract"
    PART_TIME = "Part-time"
    INTERNSHIP = "Internship"


class WorkModel(str, Enum):
    """Jobright work-model filter options."""

    ONSITE = "Onsite"
    HYBRID = "Hybrid"
    REMOTE = "Remote anywhere in the US"


class DatePosted(str, Enum):
    """Jobright date-posted filter options."""

    PAST_24_HOURS = "Past 24 hours"
    PAST_3_DAYS = "Past 3 days"
    PAST_WEEK = "Past week"
    PAST_MONTH = "Past month"


class JobFilters(BaseModel):
    """Structured filter options matching the Jobright filter bar."""

    location: Optional[str] = Field(
        default=None, description="City/state location filter."
    )
    company: Optional[str] = Field(
        default=None, description="Company name to search for."
    )
    experience_level: Optional[list[ExperienceLevel]] = Field(
        default=None, description="Experience levels to include (multi-select)."
    )
    job_type: Optional[list[JobType]] = Field(
        default=None, description="Job types to include (multi-select)."
    )
    work_model: Optional[list[WorkModel]] = Field(
        default=None, description="Work models to include (multi-select)."
    )
    date_posted: Optional[DatePosted] = Field(
        default=None, description="Recency filter (single-select)."
    )


class JobBoardScraperInput(BaseModel):
    """Input schema for JobBoardScraperTool."""

    role: str = Field(..., description="Job role / title to search for.")
    location: str = Field(..., description="Geographic location filter.")
    filters: Optional[JobFilters] = Field(
        default=None,
        description="Structured filter options for the job search.",
    )


class OrionChatbotInput(BaseModel):
    """Input schema for OrionChatbotTool."""

    question: str = Field(
        ...,
        description="Natural-language question to ask the Orion chatbot.",
    )


class EmailSenderInput(BaseModel):
    """Input schema for EmailSenderTool."""

    to_address: str = Field(..., description="Recipient email address.")
    subject: str = Field(..., description="Email subject line.")
    body: str = Field(..., description="Email body text.")


class LinkedInMessageInput(BaseModel):
    """Input schema for LinkedInMessageTool."""

    profile_url: str = Field(..., description="LinkedIn profile URL of the recipient.")
    message: str = Field(..., description="Connection note or message text.")


class WhatsAppNotifierInput(BaseModel):
    """Input schema for WhatsAppNotifierTool."""

    phone_number: str = Field(..., description="User's WhatsApp phone number.")
    message: str = Field(..., description="Notification message to send.")


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

class JobBoardScraperTool(BaseTool):
    """Scrapes job boards for matching roles and extracts contact info."""

    name: str = "Job Board Scraper"
    description: str = (
        "Scrapes job boards (LinkedIn, Indeed, etc.) for roles matching "
        "the given title, location, and filters. Returns a JSON list of "
        "matching jobs with recruiter/hiring-manager contact details."
    )
    def _run(
        self,
        role: str,
        location: str,
        filters: Optional[dict] = None,
    ) -> str:
        """Runs Crawl4AI headlessly to login to JobRight and scrape jobs."""
        import asyncio
        import json
        import os

        from crawl4ai import AsyncWebCrawler
        from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig, CacheMode

        # Parse filters into a JobFilters model if provided as dict
        parsed_filters = None
        if filters:
            if isinstance(filters, dict):
                parsed_filters = JobFilters(**filters)
            elif isinstance(filters, JobFilters):
                parsed_filters = filters

        # Load credentials from .env
        email = os.environ.get("JOBRIGHT_EMAIL", "")
        password = os.environ.get("JOBRIGHT_PASSWORD", "")

        # Build the filter JS blocks dynamically
        filter_js_blocks = self._build_filter_js(parsed_filters)

        # We need to run the async crawler in a sync wrapper since crewAI tools are sync by default
        async def _scrape_jobright():
            browser_config = BrowserConfig(
                headless=True,
                verbose=False,
            )

            # Automation flow:
            # 1. Start at https://jobright.ai/
            # 2. Click Sign In, fill credentials, submit
            # 3. Wait for navigation to /jobs/recommend
            # 4. Fill search input with role, trigger enter
            # 5. Apply each filter (click → select → confirm)
            # 6. Extract jobs from #scrollableDiv
            js_script = f"""
                (async () => {{
                    const delay = ms => new Promise(res => setTimeout(res, ms));

                    // ── Helper: click a filter button by label text ──────────
                    async function openFilter(label) {{
                        const btns = document.querySelectorAll('[class*="index_filter-button"]');
                        for (const btn of btns) {{
                            if (btn.textContent.trim().includes(label)) {{
                                btn.click();
                                await delay(800);
                                return true;
                            }}
                        }}
                        return false;
                    }}

                    // ── Helper: select checkbox options by label text ────────
                    async function selectOptions(labels) {{
                        for (const label of labels) {{
                            // Find checkbox/radio labels or list items matching the text
                            const items = document.querySelectorAll(
                                '.ant-checkbox-wrapper, .ant-radio-wrapper, .ant-select-item, [class*="filter"] label, [class*="filter"] [class*="item"]'
                            );
                            for (const item of items) {{
                                if (item.textContent.trim() === label) {{
                                    item.click();
                                    await delay(300);
                                    break;
                                }}
                            }}
                        }}
                    }}

                    // ── Helper: click Confirm / OK button in dropdown ────────
                    async function clickConfirm() {{
                        const confirms = document.querySelectorAll('button');
                        for (const btn of confirms) {{
                            const txt = btn.textContent.trim().toUpperCase();
                            if (txt === 'CONFIRM' || txt === 'OK') {{
                                btn.click();
                                await delay(500);
                                return;
                            }}
                        }}
                    }}

                    // ── Helper: type into company search input ───────────────
                    async function enterCompany(company) {{
                        const input = document.querySelector('input[placeholder="Enter Company"]');
                        if (input) {{
                            const setter = Object.getOwnPropertyDescriptor(
                                window.HTMLInputElement.prototype, "value").set;
                            input.focus();
                            setter.call(input, company);
                            input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            await delay(1000);
                            // Select first autocomplete result if available
                            const firstOption = document.querySelector('.ant-select-item-option');
                            if (firstOption) firstOption.click();
                            await delay(500);
                        }}
                    }}

                    // ═══ 1. Auth Flow ════════════════════════════════════════
                    const signInBtn = document.querySelector('[class*="index_text__"]')
                        || document.querySelector('[class*="index_mobile-sign-in-button"]')
                        || Array.from(document.querySelectorAll('span, button, a')).find(
                            el => el.textContent.trim().toUpperCase() === 'SIGN IN'
                        );
                    if (signInBtn && '{email}') {{
                        signInBtn.click();
                        await delay(3000);
                        const emailInput = document.querySelector('#sign-in_email')
                            || document.querySelector('#basic_email')
                            || document.querySelector('input[placeholder="Email"]');
                        const pwdInput = document.querySelector('#sign-in_password')
                            || document.querySelector('#basic_password')
                            || document.querySelector('input[placeholder="Password"]');
                        if (emailInput && pwdInput) {{
                            const setter = Object.getOwnPropertyDescriptor(
                                window.HTMLInputElement.prototype, "value").set;
                            emailInput.focus();
                            setter.call(emailInput, '{email}');
                            emailInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            emailInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            pwdInput.focus();
                            setter.call(pwdInput, '{password}');
                            pwdInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            pwdInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            await delay(500);
                            const submit = document.querySelector('#sign-in button[type="submit"]')
                                || document.querySelector('[class*="index_sign-in-button"]')
                                || document.querySelector('.ant-btn-primary');
                            if (submit) submit.click();
                        }}
                        await delay(8000);
                    }}

                    // ═══ 2. Search Flow ══════════════════════════════════════
                    document.body.click();
                    await delay(1000);
                    const searchInput = document.querySelector('input[placeholder="Search by title or company"]');
                    if (searchInput) {{
                        const setter = Object.getOwnPropertyDescriptor(
                            window.HTMLInputElement.prototype, "value").set;
                        setter.call(searchInput, '{role}');
                        searchInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        searchInput.dispatchEvent(new KeyboardEvent('keydown', {{
                            key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true
                        }}));
                        await delay(5000);
                    }}

                    // ═══ 3. Apply Filters ════════════════════════════════════
                    {filter_js_blocks}

                    await delay(3000);  // Wait for filtered results to load
                }})();
            """

            run_config = CrawlerRunConfig(
                js_code=js_script,
                cache_mode=CacheMode.BYPASS,
                delay_before_return_html=22.0,
                css_selector='#scrollableDiv',
            )

            async with AsyncWebCrawler(config=browser_config) as crawler:
                # Always start at root, let JS do the navigation
                result = await crawler.arun(url="https://jobright.ai/", config=run_config)
                
                if not result.success:
                    return f"Failed to crawl Jobright: {result.error_message}"
                
                # Extract first few jobs from the markdown of the #scrollableDiv
                markdown_text = result.markdown[:12000] if result.markdown else "No jobs found in the scrollable view."
                
                # Extract MongoDB IDs
                import re
                ids = re.findall(r'id="([a-f0-9]{24})"[^>]*class="job-card-flag-classname', result.html)
                unique_ids = list(set(ids))
                
                # Save to Supabase
                saved_count = 0
                db_error = ""
                if unique_ids:
                    try:
                        from outreach_806.config.database import get_supabase_client
                        supabase = get_supabase_client()
                        # Upsert each ID to avoid duplicates
                        for jid in unique_ids:
                            supabase.table("job_listings").upsert(
                                {"jobright_id": jid}, 
                                on_conflict="jobright_id"
                            ).execute()
                            saved_count += 1
                    except Exception as db_e:
                        db_error = f"\n(Note: Failed to save IDs to DB: {db_e})"
                
                summary = f"Job listings from JobRight for '{role}' in '{location}' (via AI Crawler):\n\n"
                summary += f"Extracted {len(unique_ids)} unique job IDs. Saved {saved_count} to database.{db_error}\n\n"
                if unique_ids:
                    summary += "Direct URLs for the extracted jobs:\n"
                    for jid in unique_ids:
                        summary += f"- https://jobright.ai/jobs/info/{jid}\n"
                    summary += "\n"
                
                return summary + markdown_text

        try:
            return asyncio.run(_scrape_jobright())
        except Exception as e:
            return f"Error running Crawl4AI Jobright scraper: {e}"

    @staticmethod
    def _build_filter_js(filters: Optional["JobFilters"] = None) -> str:
        """Build JavaScript blocks to apply each filter on the Jobright UI.

        For checkbox-style filters (experience_level, job_type, work_model,
        date_posted): click the filter button → select matching options →
        click Confirm.
        For company: open the company filter → type into the search input →
        select the first autocomplete result.

        Args:
            filters: Parsed ``JobFilters`` model or ``None``.

        Returns:
            A string of JavaScript statements to inject into the page.
        """
        if not filters:
            return "// No filters to apply"

        blocks: list[str] = []

        # --- Location filter ---
        if filters.location:
            blocks.append(f"""
                    if (await openFilter('San Jose') || await openFilter('Location')) {{
                        await selectOptions(['{filters.location}']);
                        await clickConfirm();
                    }}""")

        # --- Company filter (search input, not checkbox) ---
        if filters.company:
            blocks.append(f"""
                    // Open the company filter panel first
                    if (await openFilter('Industry') || await openFilter('Company')) {{
                        await enterCompany('{filters.company}');
                        await clickConfirm();
                    }}""")

        # --- Experience Level filter (multi-select checkboxes) ---
        if filters.experience_level:
            labels = [level.value for level in filters.experience_level]
            labels_js = ", ".join(f"'{lbl}'" for lbl in labels)
            blocks.append(f"""
                    if (await openFilter('Senior Level') || await openFilter('Entry Level')
                        || await openFilter('Experience')) {{
                        await selectOptions([{labels_js}]);
                        await clickConfirm();
                    }}""")

        # --- Job Type filter (multi-select checkboxes) ---
        if filters.job_type:
            labels = [jt.value for jt in filters.job_type]
            labels_js = ", ".join(f"'{lbl}'" for lbl in labels)
            blocks.append(f"""
                    if (await openFilter('Full-time') || await openFilter('Contract')
                        || await openFilter('Job Type')) {{
                        await selectOptions([{labels_js}]);
                        await clickConfirm();
                    }}""")

        # --- Work Model filter (multi-select checkboxes) ---
        if filters.work_model:
            labels = [wm.value for wm in filters.work_model]
            labels_js = ", ".join(f"'{lbl}'" for lbl in labels)
            blocks.append(f"""
                    if (await openFilter('Onsite') || await openFilter('Hybrid')
                        || await openFilter('Remote') || await openFilter('Work Model')) {{
                        await selectOptions([{labels_js}]);
                        await clickConfirm();
                    }}""")

        # --- Date Posted filter (single-select) ---
        if filters.date_posted:
            blocks.append(f"""
                    if (await openFilter('Past') || await openFilter('Date Posted')) {{
                        await selectOptions(['{filters.date_posted.value}']);
                        await clickConfirm();
                    }}""")

        # Join blocks with a stabilization delay so each filter's re-render
        # completes before the next openFilter call begins.
        joined = "\n                    await delay(500);\n".join(blocks)
        return joined if joined else "// No filters to apply"


class OrionChatbotTool(BaseTool):
    """Queries the Orion chatbot for recruiter contact information."""

    name: str = "Orion Chatbot"
    description: str = (
        "Sends a natural-language question to the Orion chatbot and "
        "returns the response. Useful for finding recruiter emails and "
        "LinkedIn profiles that are not publicly listed."
    )
    args_schema: Type[BaseModel] = OrionChatbotInput

    def _run(self, question: str) -> str:
        # TODO: Implement Orion API integration
        return f"[STUB] Orion response to: '{question}'. Replace with real API call."


class EmailSenderTool(BaseTool):
    """Sends an email via SMTP or an email API."""

    name: str = "Email Sender"
    description: str = (
        "Sends an email to the specified recipient with the given subject "
        "and body. Returns delivery confirmation or error details."
    )
    args_schema: Type[BaseModel] = EmailSenderInput

    def _run(self, to_address: str, subject: str, body: str) -> str:
        # TODO: Implement SMTP / SendGrid / SES integration
        return (
            f"[STUB] Email to '{to_address}' with subject '{subject}' "
            "would be sent here. Replace with real email logic."
        )


class LinkedInMessageTool(BaseTool):
    """Sends a LinkedIn connection request or message."""

    name: str = "LinkedIn Messenger"
    description: str = (
        "Sends a connection request with a personalised note, or a "
        "direct message, to the specified LinkedIn profile."
    )
    args_schema: Type[BaseModel] = LinkedInMessageInput

    def _run(self, profile_url: str, message: str) -> str:
        # TODO: Implement LinkedIn API / automation integration
        return (
            f"[STUB] LinkedIn message to '{profile_url}': '{message}'. "
            "Replace with real LinkedIn logic."
        )


class WhatsAppNotifierTool(BaseTool):
    """Sends a WhatsApp notification to the user for approval."""

    name: str = "WhatsApp Notifier"
    description: str = (
        "Sends a WhatsApp message to the user containing the outreach "
        "draft for review. Returns the user's approval or denial."
    )
    args_schema: Type[BaseModel] = WhatsAppNotifierInput

    def _run(self, phone_number: str, message: str) -> str:
        # TODO: Implement Twilio WhatsApp API integration
        return (
            f"[STUB] WhatsApp message to '{phone_number}': '{message}'. "
            "Replace with real Twilio / WhatsApp Business API logic."
        )
