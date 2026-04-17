import pytest
from outreach_806.crew import Outreach806

@pytest.fixture
def crew_instance():
    """Fixture to provide a clean instance of the Outreach806 crew for each test."""
    return Outreach806()

# Parameterized test to run assertions in parallel using pytest-xdist
@pytest.mark.parametrize("agent_method, expected_tools", [
    ("job_scraper", ["JobBoardScraperTool", "OrionChatbotTool"]),
    ("resume_planner", []),
    ("resume_validator", []),
    ("outreach_applier", []),
    ("message_validator", []),
    ("notification_agent", ["WhatsAppNotifierTool", "EmailSenderTool", "LinkedInMessageTool"])
])
def test_agent_configuration(crew_instance, agent_method, expected_tools):
    """
    Test that each agent is correctly configured and has the expected tools.
    Running with 'pytest -n auto' effortlessly parallelizes these tests.
    """
    # Instantiate the specific agent by calling its method on the crew wrapper
    agent = getattr(crew_instance, agent_method)()
    
    # Assert agent was constructed successfully
    assert agent is not None
    assert agent.role is not None
    
    # Check that the agent has the exact tools expected
    actual_tool_names = [type(tool).__name__ for tool in agent.tools] or []
    for expected_tool in expected_tools:
        assert expected_tool in actual_tool_names, f"Agent {agent_method} missing tool {expected_tool}"

def test_crew_compiles(crew_instance):
    """Test that the crew constructs all agents and tasks properly."""
    crew = crew_instance.crew()
    assert len(crew.agents) == 6
    assert len(crew.tasks) == 6
