"""Outreach 806 crew definition.

Wires 6 agents to 6 sequential tasks that form the job-application
outreach pipeline.
"""

from typing import List

from crewai import Agent, Crew, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from outreach_806.tools.custom_tool import (
    EmailSenderTool,
    JobBoardScraperTool,
    LinkedInMessageTool,
    OrionChatbotTool,
    WhatsAppNotifierTool,
)


@CrewBase
class Outreach806:
    """Outreach 806 crew — automated job outreach pipeline."""

    agents: List[BaseAgent]
    tasks: List[Task]

    # ------------------------------------------------------------------
    # Agents
    # ------------------------------------------------------------------

    @agent
    def job_scraper(self) -> Agent:
        """Scrapes job boards and extracts contacts."""
        return Agent(
            config=self.agents_config["job_scraper"],  # type: ignore[index]
            tools=[JobBoardScraperTool(), OrionChatbotTool()],
            verbose=True,
        )

    @agent
    def resume_planner(self) -> Agent:
        """Tailors the master resume for each job."""
        return Agent(
            config=self.agents_config["resume_planner"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def resume_validator(self) -> Agent:
        """Validates the tailored resume against the JD."""
        return Agent(
            config=self.agents_config["resume_validator"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def outreach_applier(self) -> Agent:
        """Drafts personalised outreach messages."""
        return Agent(
            config=self.agents_config["outreach_applier"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def message_validator(self) -> Agent:
        """Validates the drafted outreach messages."""
        return Agent(
            config=self.agents_config["message_validator"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def notification_agent(self) -> Agent:
        """Notifies the user and dispatches approved messages."""
        return Agent(
            config=self.agents_config["notification_agent"],  # type: ignore[index]
            tools=[
                WhatsAppNotifierTool(),
                EmailSenderTool(),
                LinkedInMessageTool(),
            ],
            verbose=True,
        )

    # ------------------------------------------------------------------
    # Tasks
    # ------------------------------------------------------------------

    @task
    def scrape_jobs_task(self) -> Task:
        """Scrape matching job listings."""
        return Task(
            config=self.tasks_config["scrape_jobs_task"],  # type: ignore[index]
        )

    @task
    def tailor_resume_task(self) -> Task:
        """Tailor resume for each job."""
        return Task(
            config=self.tasks_config["tailor_resume_task"],  # type: ignore[index]
        )

    @task
    def validate_resume_task(self) -> Task:
        """Validate the tailored resume."""
        return Task(
            config=self.tasks_config["validate_resume_task"],  # type: ignore[index]
        )

    @task
    def draft_outreach_task(self) -> Task:
        """Draft the outreach messages."""
        return Task(
            config=self.tasks_config["draft_outreach_task"],  # type: ignore[index]
        )

    @task
    def validate_message_task(self) -> Task:
        """Validate the drafted outreach messages."""
        return Task(
            config=self.tasks_config["validate_message_task"],  # type: ignore[index]
        )

    @task
    def notify_and_send_task(self) -> Task:
        """Notify user and dispatch on approval."""
        return Task(
            config=self.tasks_config["notify_and_send_task"],  # type: ignore[index]
            output_file="outreach_report.md",
        )

    # ------------------------------------------------------------------
    # Crew
    # ------------------------------------------------------------------

    @crew
    def crew(self) -> Crew:
        """Creates the Outreach 806 crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
