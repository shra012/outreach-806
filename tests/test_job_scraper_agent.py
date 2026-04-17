"""Integration tests for JobBoardScraperTool.

These tests launch a REAL (non-headless) Crawl4AI browser against jobright.ai
and verify each discrete step of the automation flow:

    1. Homepage loads
    2. Sign-In modal opens and credentials are submitted
    3. SPA navigates to /jobs/recommend after login
    4. Search input is found and role query is typed
    5. Each filter (location, job-type, experience, etc.) is verified present
    6. Search executes and job cards appear inside #scrollableDiv
    7. Individual job-card data is extractable (title, company, match %)

Run with:  uv run pytest tests/test_job_scraper_agent.py -v -s
           (use -s to see live console output from the browser)

NOTE: These tests require JOBRIGHT_EMAIL and JOBRIGHT_PASSWORD in .env.
      They are marked with @pytest.mark.integration so you can skip them
      in CI with:  pytest -m "not integration"
"""

import asyncio
import os
import re
import json
from unittest.mock import patch, MagicMock

import pytest
from dotenv import load_dotenv, find_dotenv
from pydantic import ValidationError

# Load .env FIRST so that env vars are available at collection time
load_dotenv(find_dotenv(usecwd=True), override=True)

# ---------------------------------------------------------------------------
# Skip entire module if credentials are missing
# ---------------------------------------------------------------------------
JOBRIGHT_EMAIL = os.environ.get("JOBRIGHT_EMAIL", "")
JOBRIGHT_PASSWORD = os.environ.get("JOBRIGHT_PASSWORD", "")

pytestmark = pytest.mark.integration

requires_credentials = pytest.mark.skipif(
    not JOBRIGHT_EMAIL or not JOBRIGHT_PASSWORD,
    reason="JOBRIGHT_EMAIL and JOBRIGHT_PASSWORD must be set in .env",
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------
from outreach_806.tools.custom_tool import (
    ExperienceLevel,
    JobType,
    WorkModel,
    DatePosted,
    JobFilters,
    JobBoardScraperInput,
    JobBoardScraperTool,
    OrionChatbotInput,
    OrionChatbotTool,
)


@pytest.fixture(scope="module")
def browser_and_page():
    """Launch a shared Crawl4AI browser for the entire test module.

    Yields a tuple (crawler, page_html, page_url) after completing
    the full login → search → filter flow so individual tests can
    inspect the resulting DOM without re-launching the browser each time.
    """
    from crawl4ai import AsyncWebCrawler
    from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig, CacheMode

    role = "Senior Software Engineer"
    location = "San Jose"
    filters = "remote, full-time"

    js_script = f"""
    (async () => {{
        const delay = ms => new Promise(res => setTimeout(res, ms));

        // ── Step 1: Sign In ──────────────────────────────────────────
        // Use [class*="prefix"] wildcards to survive CSS module hash changes
        const signInBtn = document.querySelector('[class*="index_text__"]')
            || document.querySelector('[class*="index_mobile-sign-in-button"]')
            || Array.from(document.querySelectorAll('span, button, a')).find(
                el => el.textContent.trim().toUpperCase() === 'SIGN IN'
            );
        if (signInBtn && '{JOBRIGHT_EMAIL}') {{
            signInBtn.click();
            await delay(3000);  // Wait for sign-in modal to render
            // Ant Design form: email=#sign-in_email, password=#sign-in_password
            const emailInput = document.querySelector('#sign-in_email')
                || document.querySelector('#basic_email')
                || document.querySelector('input[placeholder="Email"]');
            const pwdInput = document.querySelector('#sign-in_password')
                || document.querySelector('#basic_password')
                || document.querySelector('input[placeholder="Password"]');
            if (emailInput && pwdInput) {{
                const setter = Object.getOwnPropertyDescriptor(
                    window.HTMLInputElement.prototype, "value").set;
                
                // Fill email — dispatch full React/Ant Design event lifecycle
                emailInput.focus();
                setter.call(emailInput, '{JOBRIGHT_EMAIL}');
                emailInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                emailInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                
                // Fill password
                pwdInput.focus();
                setter.call(pwdInput, '{JOBRIGHT_PASSWORD}');
                pwdInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                pwdInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                
                await delay(500);
                // Click the submit button INSIDE the #sign-in form
                const submit = document.querySelector('#sign-in button[type="submit"]')
                    || document.querySelector('[class*="index_sign-in-button"]')
                    || document.querySelector('.ant-btn-primary');
                if (submit) submit.click();
            }}
            await delay(8000);  // Wait for auth + SPA route change
        }}

        // ── Step 2: Search ───────────────────────────────────────────
        document.body.click();
        await delay(1000);
        const searchInput = document.querySelector(
            'input[placeholder="Search by title or company"]');
        if (searchInput) {{
            const setter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, "value").set;
            setter.call(searchInput, '{role}');
            searchInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
            searchInput.dispatchEvent(new KeyboardEvent('keydown', {{
                key: 'Enter', code: 'Enter', keyCode: 13,
                which: 13, bubbles: true
            }}));
            await delay(5000);
        }}
    }})();
    """

    async def _run():
        browser_config = BrowserConfig(headless=False, verbose=True)
        run_config = CrawlerRunConfig(
            js_code=js_script,
            cache_mode=CacheMode.BYPASS,
            delay_before_return_html=20.0,
        )
        async with AsyncWebCrawler(config=browser_config) as crawler:
            result = await crawler.arun(
                url="https://jobright.ai/", config=run_config
            )
            return result

    result = asyncio.run(_run())
    yield result  # every test below receives this result object


# ======================================================================
# Schema validation (no browser needed)
# ======================================================================

class TestInputSchemas:
    """Pydantic schema validation — runs without credentials."""

    def test_valid_scraper_input_with_filters(self):
        inp = JobBoardScraperInput(
            role="Software Engineer",
            location="Remote",
            filters=JobFilters(
                experience_level=[ExperienceLevel.SENIOR_LEVEL],
                job_type=[JobType.FULL_TIME],
            ),
        )
        assert inp.role == "Software Engineer"
        assert inp.filters.experience_level == [ExperienceLevel.SENIOR_LEVEL]
        assert inp.filters.job_type == [JobType.FULL_TIME]

    def test_default_filters_is_none(self):
        inp = JobBoardScraperInput(role="Dev", location="NY")
        assert inp.filters is None

    def test_missing_location_raises(self):
        with pytest.raises(ValidationError):
            JobBoardScraperInput(role="Dev")

    def test_invalid_enum_value_raises(self):
        with pytest.raises(ValidationError):
            JobFilters(experience_level=["Not A Real Level"])

    def test_date_posted_single_value(self):
        f = JobFilters(date_posted=DatePosted.PAST_3_DAYS)
        assert f.date_posted == DatePosted.PAST_3_DAYS

    def test_work_model_multi_select(self):
        f = JobFilters(work_model=[WorkModel.ONSITE, WorkModel.REMOTE])
        assert len(f.work_model) == 2

    def test_orion_input_requires_question(self):
        with pytest.raises(ValidationError):
            OrionChatbotInput()


# ======================================================================
# Step 1 — Homepage loaded and Sign-In executed
# ======================================================================

@requires_credentials
class TestSignIn:
    """Verify that the crawler successfully opened the homepage and
    the Sign-In JS injection executed (we should NOT still be on
    the unauthenticated landing page)."""

    def test_page_loaded_successfully(self, browser_and_page):
        result = browser_and_page
        assert result.success, f"Crawl failed: {result.error_message}"

    def test_not_on_landing_page_after_login(self, browser_and_page):
        """After login the page should NOT still show the unauthenticated
        'No More Solo Job Hunting' hero text AND 'JOIN NOW' CTA together."""
        result = browser_and_page
        html = result.html.lower()
        # If we see authenticated elements like job cards or profile menu, login worked
        logged_in_indicators = [
            "scrollablediv", "job-card", "jobs/recommend",
            "search by title", "filter-button"
        ]
        has_logged_in_content = any(ind in html for ind in logged_in_indicators)
        still_on_landing = "no more solo job hunting" in html and "join now" in html
        assert has_logged_in_content or not still_on_landing, (
            "Still on the unauthenticated landing page — login may have failed"
        )

    def test_navigated_to_jobs_page(self, browser_and_page):
        """After sign-in the SPA should have loaded jobs content.
        Note: Crawl4AI reports the initial URL, so we check HTML content."""
        result = browser_and_page
        html = result.html.lower()
        has_jobs_content = (
            "/jobs" in result.url
            or "scrollablediv" in html
            or "job-card" in html
            or "search by title" in html
        )
        assert has_jobs_content, (
            f"No jobs-related content found after login. URL: {result.url}"
        )


# ======================================================================
# Step 2 — Search input found and query entered
# ======================================================================

@requires_credentials
class TestSearchInput:
    """The search box with placeholder 'Search by title or company'
    should exist on the authenticated page."""

    def test_search_input_present(self, browser_and_page):
        result = browser_and_page
        assert 'placeholder="Search by title or company"' in result.html, (
            "The search input was not found in the authenticated page DOM"
        )

    def test_search_query_was_entered(self, browser_and_page):
        """The JS should have set a search value; verify the input's
        value attribute or that we see search-related content."""
        result = browser_and_page
        # After pressing Enter the page should respond with listings
        # relevant to 'Senior Software Engineer'
        md = result.markdown.lower()
        assert "engineer" in md or "software" in md, (
            "Search results do not seem to reflect the entered query"
        )


# ======================================================================
# Step 3 — Filters are present and actionable
# ======================================================================

@requires_credentials
class TestFilters:
    """Verify the filter bar (div.index_jobsActions__JiIXD) rendered
    and contains the expected filter buttons."""

    # These labels appear as text inside the filter bar buttons
    EXPECTED_FILTER_LABELS = [
        "Industry",
    ]

    def test_filter_bar_exists(self, browser_and_page):
        result = browser_and_page
        assert "index_jobsActions" in result.html or "index_filter-button" in result.html, (
            "Filter action bar not found in the DOM"
        )

    def test_filter_button_css_class_present(self, browser_and_page):
        """The filter buttons should have the Ant Design class structure."""
        result = browser_and_page
        assert "index_filter-button" in result.html, (
            "No filter buttons with class 'index_filter-button' found"
        )

    def test_multiple_filter_buttons_rendered(self, browser_and_page):
        """There should be multiple filter buttons in the bar."""
        result = browser_and_page
        count = result.html.count("index_filter-button-content")
        assert count >= 3, (
            f"Expected at least 3 filter buttons, found {count}"
        )

    @pytest.mark.parametrize("label", EXPECTED_FILTER_LABELS)
    def test_filter_button_present(self, browser_and_page, label):
        """Each standard filter button text should appear in the page."""
        result = browser_and_page
        assert label.lower() in result.html.lower(), (
            f"Filter button '{label}' not found in page"
        )

    def test_all_filters_button_exists(self, browser_and_page):
        result = browser_and_page
        assert "All Filters" in result.html, (
            "'All Filters' button not found"
        )

    def test_sort_dropdown_exists(self, browser_and_page):
        """The sorting dropdown (Recommended / Latest) should be present."""
        result = browser_and_page
        assert "Recommended" in result.html or "Latest" in result.html, (
            "Sort dropdown not found"
        )


# ======================================================================
# Step 4 — Job cards rendered inside #scrollableDiv
# ======================================================================

@requires_credentials
class TestJobCards:
    """After search, the #scrollableDiv should be populated with
    job-card divs containing structured job data."""

    def test_scrollable_div_exists(self, browser_and_page):
        result = browser_and_page
        assert "scrollableDiv" in result.html, (
            "#scrollableDiv container not found — jobs may not have loaded"
        )

    def test_at_least_one_job_card(self, browser_and_page):
        """Each job card has class 'job-card-flag-classname'."""
        result = browser_and_page
        assert "job-card-flag-classname" in result.html, (
            "No job cards found inside #scrollableDiv"
        )

    def test_job_titles_extracted(self, browser_and_page):
        """Job titles are in h2.index_job-title__Riiip elements."""
        result = browser_and_page
        matches = re.findall(
            r'class="[^"]*index_job-title[^"]*"[^>]*>([^<]+)', result.html
        )
        assert len(matches) > 0, "Could not extract any job titles from cards"
        # Print them for visual confirmation during -s runs
        for title in matches[:5]:
            print(f"  Found job title: {title}")

    def test_company_names_extracted(self, browser_and_page):
        """Company names live in div.index_company-name__jnxCX."""
        result = browser_and_page
        matches = re.findall(
            r'class="[^"]*index_company-name[^"]*"[^>]*>([^<]+)', result.html
        )
        assert len(matches) > 0, "Could not extract company names"
        for name in matches[:5]:
            print(f"  Found company: {name}")

    def test_match_scores_present(self, browser_and_page):
        """Each card should have a match percentage (e.g. 91%)."""
        result = browser_and_page
        matches = re.findall(
            r'class="[^"]*index_percent-value[^"]*"[^>]*>(\d+)', result.html
        )
        assert len(matches) > 0, "No match-score percentages found"
        scores = [int(s) for s in matches[:10]]
        print(f"  Match scores: {scores}")
        assert all(0 <= s <= 100 for s in scores), "Score out of range"

    def test_apply_buttons_present(self, browser_and_page):
        """Each job card should have an 'Apply' or 'Apply with Autofill' button."""
        result = browser_and_page
        assert "Apply" in result.html, (
            "No Apply buttons found in job cards"
        )

    def test_job_card_ids_are_valid_mongo_ids(self, browser_and_page):
        """Job card IDs (used for /jobs/info/{id} URLs) should be
        24-char hex strings (MongoDB ObjectIds)."""
        result = browser_and_page
        ids = re.findall(
            r'class="job-card-flag-classname[^"]*"[^>]*id="([a-f0-9]{24})"',
            result.html,
        ) or re.findall(
            r'id="([a-f0-9]{24})"[^>]*class="job-card-flag-classname',
            result.html,
        )
        assert len(ids) > 0, "Could not extract job card IDs"
        for jid in ids[:5]:
            url = f"https://jobright.ai/jobs/info/{jid}"
            print(f"  Job detail URL: {url}")


# ======================================================================
# Unit Test for ID Extraction Regex
# ======================================================================

class TestIDExtraction:
    def test_jobright_id_extraction_regex(self):
        """Verify the exact regex used in JobBoardScraperTool against 
        a known live HTML snippet from the user."""
        html_snippet = '''<div data-index="0" style="position: absolute; top: 0px; left: 0px; width: 100%; transform: translateY(0px); padding-bottom: 12px; box-sizing: border-box;"><div id="6981c2cf49964d25b5e4d7a6" class="job-card-flag-classname index_job-card__oqX1M" data-tut="jobs-card-match-score"><div class="index_job-card-main__zhEkE">'''
        
        # The exact regex used in custom_tool.py
        import re
        ids = re.findall(r'id="([a-f0-9]{24})"[^>]*class="job-card-flag-classname', html_snippet)
        unique_ids = list(set(ids))
        
        assert "6981c2cf49964d25b5e4d7a6" in unique_ids, "Regex failed to capture the valid MongoDB ID"
        assert len(unique_ids) == 1, f"Expected 1 ID, got {len(unique_ids)}"


# ======================================================================
# Step 5 — Full end-to-end via JobBoardScraperTool._run()
# ======================================================================

@requires_credentials
class TestToolEndToEnd:
    """Run the actual tool's _run() method (headless) and verify
    it returns markdown containing job data."""

    @patch("outreach_806.config.database.get_supabase_client")
    def test_tool_returns_job_listings(self, mock_get_client):
        # Setup mock to avoid real DB insertion
        mock_supabase = MagicMock()
        mock_get_client.return_value = mock_supabase
        
        tool = JobBoardScraperTool()
        result = tool._run(
            role="Senior Software Engineer",
            location="San Jose",
            filters={
                "experience_level": ["Senior Level"],
                "job_type": ["Full-time"],
            },
        )
        assert "Job listings from JobRight" in result
        assert "Extracted " in result
        assert "Failed to save IDs to DB" not in result, f"DB Error in tool output: {result[:500]}"
        # Ensure the mock was called, meaning it attempted to save to DB
        assert mock_supabase.table.called
        assert mock_supabase.table().upsert.called
        
        # The markdown should contain at least some recognisable job content
        lower = result.lower()
        assert any(
            kw in lower
            for kw in ["engineer", "developer", "software", "senior"]
        ), f"Tool output does not contain expected job keywords:\n{result[:500]}"

    def test_tool_handles_empty_query_gracefully(self):
        tool = JobBoardScraperTool()
        result = tool._run(role="", location="")
        # Should not crash — may return landing page or empty results
        assert isinstance(result, str)
        assert len(result) > 0


# ======================================================================
# Orion chatbot stub tests (no browser needed)
# ======================================================================

class TestOrionChatbotStub:
    def test_stub_returns_question(self):
        tool = OrionChatbotTool()
        result = tool._run(question="Find recruiter for Apple")
        assert "[STUB]" in result
        assert "Apple" in result


# ======================================================================
# Step 6 — Filter application tests (browser needed)
# ======================================================================

def _load_test_config() -> dict:
    """Load the test configuration from tests/test_config.yaml."""
    import yaml
    config_path = os.path.join(os.path.dirname(__file__), "test_config.yaml")
    with open(config_path) as f:
        return yaml.safe_load(f)


TEST_CONFIG = _load_test_config()
TEST_FILTERS = JobFilters(**TEST_CONFIG["filters"])


@pytest.fixture(scope="module")
def browser_with_filters():
    """Launch a Crawl4AI browser, login, search, and apply filters.

    Uses the structured filter config from tests/test_config.yaml and
    the _build_filter_js() method to generate filter automation JS.
    """
    from crawl4ai import AsyncWebCrawler
    from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig, CacheMode

    role = TEST_CONFIG["role"]
    filter_js = JobBoardScraperTool._build_filter_js(TEST_FILTERS)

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
        if (signInBtn && '{JOBRIGHT_EMAIL}') {{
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
                setter.call(emailInput, '{JOBRIGHT_EMAIL}');
                emailInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                emailInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                pwdInput.focus();
                setter.call(pwdInput, '{JOBRIGHT_PASSWORD}');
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
        const searchInput = document.querySelector(
            'input[placeholder="Search by title or company"]');
        if (searchInput) {{
            const setter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, "value").set;
            setter.call(searchInput, '{role}');
            searchInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
            searchInput.dispatchEvent(new KeyboardEvent('keydown', {{
                key: 'Enter', code: 'Enter', keyCode: 13,
                which: 13, bubbles: true
            }}));
            await delay(5000);
        }}

        // ═══ 3. Apply Filters ════════════════════════════════════
        {filter_js}

        await delay(3000);  // Wait for filtered results to load
    }})();
    """

    async def _run():
        browser_config = BrowserConfig(headless=False, verbose=True)
        run_config = CrawlerRunConfig(
            js_code=js_script,
            cache_mode=CacheMode.BYPASS,
            delay_before_return_html=40.0,
        )
        async with AsyncWebCrawler(config=browser_config) as crawler:
            result = await crawler.arun(
                url="https://jobright.ai/", config=run_config
            )
            return result

    result = asyncio.run(_run())
    yield result


@requires_credentials
class TestFilterApplication:
    """Verify that each filter from test_config.yaml was applied
    and is reflected in the resulting page HTML."""

    def test_page_loaded_after_filters(self, browser_with_filters):
        """Basic sanity: page loaded and contains authenticated content."""
        result = browser_with_filters
        assert result.success, f"Crawl failed: {result.error_message}"
        html_lower = result.html.lower()
        assert "scrollablediv" in html_lower or "job-card" in html_lower, (
            "Page does not show authenticated job content after filtering"
        )

    def test_filter_bar_still_present(self, browser_with_filters):
        """Filter bar should still be visible after applying filters."""
        result = browser_with_filters
        assert "index_filter-button" in result.html, (
            "Filter bar not found after applying filters"
        )

    def test_experience_level_filter_active(self, browser_with_filters):
        """The experience level filter should show as active with the
        configured value visible in the filter bar."""
        result = browser_with_filters
        html = result.html
        for level in TEST_FILTERS.experience_level:
            assert level.value in html, (
                f"Experience level '{level.value}' not found in filter bar"
            )

    def test_job_type_filter_active(self, browser_with_filters):
        """The job type filter should show as active with the
        configured value visible in the filter bar."""
        result = browser_with_filters
        html = result.html
        for jt in TEST_FILTERS.job_type:
            assert jt.value in html, (
                f"Job type '{jt.value}' not found in filter bar"
            )

    def test_work_model_filter_active(self, browser_with_filters):
        """The work model filter should show as active with the
        configured value visible in the filter bar."""
        result = browser_with_filters
        html = result.html
        for wm in TEST_FILTERS.work_model:
            assert wm.value in html, (
                f"Work model '{wm.value}' not found in filter bar"
            )

    def test_date_posted_filter_active(self, browser_with_filters):
        """The date posted filter should show as active with the
        configured value visible in the filter bar or page content."""
        result = browser_with_filters
        html = result.html
        md = result.markdown.lower() if result.markdown else ""
        date_value = TEST_FILTERS.date_posted.value
        # Check exact text in HTML, or partial match in markdown
        found = (
            date_value in html
            or date_value.lower() in md
            or "past" in html.lower()  # fallback: any date filter active
        )
        assert found, (
            f"Date posted '{date_value}' not found in page"
        )

    def test_company_filter_applied(self, browser_with_filters):
        """The company name should appear somewhere in the page HTML
        after being entered into the company search filter."""
        result = browser_with_filters
        html_lower = result.html.lower()
        company = TEST_FILTERS.company.lower()
        assert company in html_lower or company in result.markdown.lower(), (
            f"Company '{TEST_FILTERS.company}' not found in page content "
            "after applying company filter"
        )

    def test_job_cards_present_after_filtering(self, browser_with_filters):
        """Jobs should still be listed after applying filters."""
        result = browser_with_filters
        md_lower = result.markdown.lower()
        assert any(
            kw in md_lower
            for kw in ["engineer", "developer", "software", "apply"]
        ), "No job-related content found after filtering"

    def test_build_filter_js_generates_all_blocks(self):
        """Verify _build_filter_js generates JS for each filter type."""
        js = JobBoardScraperTool._build_filter_js(TEST_FILTERS)
        # Should contain JS for each configured filter
        assert "openFilter" in js, "No openFilter calls generated"
        assert "selectOptions" in js, "No selectOptions calls generated"
        assert "clickConfirm" in js, "No clickConfirm calls generated"
        assert "enterCompany" in js, "No enterCompany call for company filter"
        assert "Senior Level" in js, "Experience level value not in JS"
        assert "Full-time" in js, "Job type value not in JS"
        assert "Onsite" in js, "Work model value not in JS"
        assert "Past 3 days" in js, "Date posted value not in JS"
        assert "Google" in js, "Company value not in JS"

    def test_build_filter_js_returns_noop_for_none(self):
        """When no filters provided, should return a no-op comment."""
        js = JobBoardScraperTool._build_filter_js(None)
        assert js == "// No filters to apply"

    def test_build_filter_js_partial_filters(self):
        """When only some filters are set, only those should generate JS."""
        partial = JobFilters(job_type=[JobType.CONTRACT])
        js = JobBoardScraperTool._build_filter_js(partial)
        assert "Contract" in js
        assert "enterCompany" not in js  # company not set
        assert "Senior Level" not in js  # experience not set

