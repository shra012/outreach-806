import os
import sys

# Ensure the src directory is in the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

from dotenv import load_dotenv
load_dotenv()

from crewai import Crew
from outreach_806.crew import Outreach806

def test_single_agent():
    print("Initializing Outreach806 configuration...")
    crew_definition = Outreach806()
    
    # Instantiate the specific agent and task
    scraper_agent = crew_definition.job_scraper()
    scraper_task = crew_definition.scrape_jobs_task()
    
    print("Creating a mini-crew with ONLY the Job Scraper Agent...")
    single_agent_crew = Crew(
        agents=[scraper_agent],
        tasks=[scraper_task],
        verbose=True
    )
    
    # Inputs for the scrape_jobs_task
    inputs = {
        'role': 'Senior Software Engineer',
        'location': 'San Francisco, CA',
        'filters': {
            'experience_level': ['Senior Level'],
            'job_type': ['Full-time']
        }
    }
    
    print(f"\nKicking off the mini-crew with inputs:\n{inputs}\n")
    print("-" * 50)
    
    # Run the crew
    result = single_agent_crew.kickoff(inputs=inputs)
    
    print("\n" + "=" * 50)
    print("FINAL OUTPUT FROM AGENT:")
    print("=" * 50)
    print(result)

if __name__ == "__main__":
    test_single_agent()
