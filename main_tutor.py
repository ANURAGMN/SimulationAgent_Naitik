import threading
import time
import json # Import the JSON library
from rich.console import Console
from rich.prompt import Prompt

# --- 1. Import Our Components ---
import tutor_server 
from tutor_graph import build_graph, TutorState




# --- 2. Define and Load our Context ---
# This is the list of "tools" our agent knows about.
SIMULATION_PARAMETERS = """
--- AVAILABLE SIMULATION PARAMETERS ---
- `ph_value` (number, 0-14): Sets the pH of the liquid in the pH Explorer.
- `beaker_volume` (number, 10-100): Sets the volume of liquid in the pH Explorer.
- `add_type` (string, "acid" or "base"): Sets the dropper in the Neutralization Lab.
- `add_conc` (number, 0.01-1.0): Sets the concentration (M) of the dropper liquid.
- `drop_vol` (number, 0.1-1.0): Sets the volume (mL) of a single drop.
- `is_interactive` (string, "true" or "false"): Must be "false" for demonstrations and "true" for student tasks.
"""

def load_and_prepare_context(json_file_path: str, concept_key: list) -> str:
    """
    Loads the knowledge base JSON, extracts the data for a specific concept,
    and formats it into a clean string for the LLM.
    """
    console = Console()
    console.print(f"[dim]Loading knowledge from '{json_file_path}'...[/dim]")
    try:
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        console.print(f"[bold red]Error: The file '{json_file_path}' was not found.[/bold red]")
        return ""
    except json.JSONDecodeError:
        console.print(f"[bold red]Error: The file '{json_file_path}' is not valid JSON.[/bold red]")
        return ""
    for topics in concept_key:
        # Get the specific concept data from the JSON
        concept_data = data.get(topics)
        if not concept_data:
            console.print(f"[bold red]Error: Concept key '{topics}' not found in the JSON file.[/bold red]")
            return ""

        # Define which JSON fields contain the best text for the agent to learn from
        text_keys_to_include = ["Description", "Detail", "Working", "Intuition / Logical Flow", "Critical Thinking"]
        
        # Build a single, clean text block for the agent
        full_text_context = f"--- TEXTBOOK DATA FOR: {topics} ---\n\n"
        
        for key in text_keys_to_include:
            content = concept_data.get(key)
            if content:
                if isinstance(content, list):
                    # Format lists (like "Working") cleanly
                    full_text_context += f"## {key}:\n"
                    for item in content:
                        full_text_context += f"- {item}\n"
                    full_text_context += "\n"
                else:
                    # Format simple text fields
                    full_text_context += f"## {key}:\n{content}\n\n"
        
        console.print("[green]✓ Knowledge base processed successfully.[/green]")
        #console.print(f"{full_text_context}\n{SIMULATION_PARAMETERS}")
        # Combine the textbook data with the simulation parameter data
    return f"{full_text_context}\n{SIMULATION_PARAMETERS}"





# --- 3. Define the Main Application Class ---

class SimulationTutor:
    
    def __init__(self, simulation_context):
        self.console = Console()
        self.agent_app = build_graph() # Compile the LangGraph "brain"
                
        self.conversation_config = {
            "configurable": {
                "thread_id": "student-session-1",
                "checkpoint_ns": "main-session"   # ✅ added namespace
            }
        }

        self.initial_state = {
            "simulation_context": simulation_context, # Pass the full context
            "student_level": "",
            "lesson_plan": [],
            "current_topic_index": 0,
            "simulation_params": {},
            "current_task_criteria": "",
            "student_submission": {},
            "last_assessment_result": "",
            "lesson_is_complete": False,
            "conversation_history": []
        }
        # Keep track of which topic indexes already showed their demo
        self.demo_shown = set()


    def _start_server(self):
        """Starts the Flask server in a background thread."""
        server_thread = threading.Thread(target=tutor_server.run_server)
        server_thread.daemon = True
        server_thread.start()
        self.console.print("   (Simulation server started in background...)\n", style="dim")
        time.sleep(1) 

    def _print_agent_messages(self, new_messages):
        """Prints any new messages from the agent to the terminal."""
        for msg in new_messages:
            if isinstance(msg, (list, tuple)) and len(msg) == 2:
                role, content = msg
                if role.lower() == "ai":
                    self.console.print(f"[bold bright_cyan]AI Tutor:[/bold bright_cyan] {content}\n")
            elif isinstance(msg, dict):
                 if msg.get("role") == "ai":
                    self.console.print(f"[bold bright_cyan]AI Tutor:[/bold bright_cyan] {msg.get('content')}\n")


    def run(self):
        """Main pedagogical loop with persistent LangGraph checkpointing."""
        self._start_server()
        self.console.print("[bold bright_cyan]AI Tutor:[/bold bright_cyan] Hello! I am your AI tutor for the Simulation Lab.\n")

        # --- Get level input ---
        level = Prompt.ask(
            "[bold bright_cyan]AI Tutor:[/bold bright_cyan] What level of topics do you want to learn?",
            choices=["Beginner", "Intermediate", "Advanced"],
            default="Beginner"
        )
        self.initial_state["student_level"] = level
        self.initial_state["conversation_history"].append(("human", f"I'd like to learn at the {level} level."))

        current_inputs = self.initial_state
        memory = self.agent_app.checkpointer  # <-- Access the MemorySaver()

        # Create a session id for the whole run
        thread_id = self.conversation_config["configurable"]["thread_id"]

        while True:
            self.console.print("\n[dim]...Agent is thinking...[/dim]")

            # --- Step 1: Try to resume existing checkpoint ---
            thread_id = self.conversation_config["configurable"]["thread_id"]
            checkpoint_ns = self.conversation_config["configurable"]["checkpoint_ns"]

            # ✅ Ensure namespace exists before accessing it
            if thread_id not in memory.storage:
                memory.storage[thread_id] = {}
            if checkpoint_ns not in memory.storage[thread_id]:
                memory.storage[thread_id][checkpoint_ns] = {}

            checkpoint = None
            try:
                checkpoint = memory.get(self.conversation_config)
            except KeyError:
                checkpoint = None

            if checkpoint:
                result = self.agent_app.resume(checkpoint)
            else:
                # ✅ Deep patch to enforce non-empty checkpoint config
                invoke_config = self.conversation_config.copy()
                if "configurable" not in invoke_config:
                    invoke_config["configurable"] = {}
                invoke_config["configurable"].setdefault("thread_id", "student-session-1")
                invoke_config["configurable"].setdefault("checkpoint_ns", "main-session")

                result = self.agent_app.invoke(
                    input=current_inputs,
                    config=invoke_config
                )



            # --- Step 2: Extract new state ---
            final_state = result.get("state", result)
            if hasattr(memory, "store"):
                memory.store(self.conversation_config, result)
            else:
                memory.storage[self.conversation_config["configurable"]["thread_id"]] = result


            # --- Step 3: Print any new AI messages ---
            prev_hist = current_inputs.get("conversation_history", [])
            conv_hist = final_state.get("conversation_history", [])
            new_messages = conv_hist[len(prev_hist):] if len(conv_hist) >= len(prev_hist) else conv_hist
            self._print_agent_messages(new_messages)

            # --- Step 4: Handle Demonstration ---
            if final_state.get("active_phase") == "demonstration":
                sim_params = dict(final_state["simulation_params"])
                topic_idx = final_state.get("current_topic_index", 0)
                explanation_text = ""
                for entry in reversed(final_state["conversation_history"]):
                    if isinstance(entry, (list, tuple)) and entry[0] == "ai":
                        explanation_text = entry[1]
                        break
                sim_params["explanation_text"] = explanation_text

                self.console.print(f"[bold blue]Starting demonstration simulation (topic index: {topic_idx})...[/bold blue]")
                tutor_server.launch_simulation(sim_params)

                tutor_server.close_event.wait()
                tutor_server.close_event.clear()
                self.console.print("[green]Student closed demo. Proceeding to next step...[/green]")

                # Mark demo as observed
                current_inputs = dict(final_state)
                current_inputs["demo_observed"] = True
                current_inputs["simulation_params"]["is_interactive"] = "true"
                conv = list(current_inputs.get("conversation_history", []))
                conv.append(("human", "(Demo observed and closed)"))
                current_inputs["conversation_history"] = conv

                # --- Universal save helper ---
                if hasattr(memory, "store"):  # new API
                    memory.store(self.conversation_config, {"state": current_inputs})
                else:  # fallback for older versions
                    memory.storage[self.conversation_config["configurable"]["thread_id"]] = {"state": current_inputs}

                continue

            # --- Step 5: Handle Task Phase ---
            if final_state.get("active_phase") == "task":
                sim_params = dict(final_state["simulation_params"])
                ai_msgs = [m[1] for m in final_state["conversation_history"]
                        if isinstance(m, (list, tuple)) and m[0] == "ai"]
                sim_params["task_text"] = ai_msgs[-1] if ai_msgs else ""

                self.console.print("[bold yellow]ACTION: Waiting for you to complete the task in the browser...[/bold yellow]")
                tutor_server.launch_simulation(sim_params)

                tutor_server.submission_event.wait()
                submission_data = tutor_server.student_submission
                tutor_server.submission_event.clear()
                tutor_server.student_submission = {}

                self.console.print("[green]Submission received! Evaluating your task...[/green]")
                current_inputs = dict(final_state)
                current_inputs.update({
                    "student_submission": submission_data,
                    "conversation_history": current_inputs.get("conversation_history", [])
                    + [("human", f"(Completed simulation with data: {submission_data})")],
                })

                # --- Universal save helper ---
                if hasattr(memory, "store"):  # new API
                    memory.store(self.conversation_config, {"state": current_inputs})
                else:  # fallback for older versions
                    memory.storage[self.conversation_config["configurable"]["thread_id"]] = {"state": current_inputs}

                continue

            # --- Step 6: Completion ---
            if final_state.get("lesson_is_complete"):
                self.console.print("[bold green]Lesson complete! Well done.[/bold green]")
                break

            # Default: carry forward full state
            current_inputs = final_state
            # --- Universal save helper ---
            if hasattr(memory, "store"):  # new API
                memory.store(self.conversation_config, {"state": current_inputs})
            else:  # fallback for older versions
                memory.storage[self.conversation_config["configurable"]["thread_id"]] = {"state": current_inputs}





# --- 4. Start the Application ---
if __name__ == "__main__":
    
    # <<< SET THE PATH TO YOUR JSON FILE HERE >>>
    JSON_KNOWLEDGE_PATH = "2.json"
    
    # <<< SET THE CONCEPT KEY YOU WANT TO TEACH HERE >>>
    # (This is the top-level key in your JSON, e.g., "Life Processes")
    CONCEPT_TO_TEACH = ["Acids"]

    # Load and process the knowledge base
    SIMULATION_CONTEXT = load_and_prepare_context(JSON_KNOWLEDGE_PATH, CONCEPT_TO_TEACH)
    
    if SIMULATION_CONTEXT:
        tutor = SimulationTutor(simulation_context=SIMULATION_CONTEXT)
        tutor.run()
    else:
        print("Failed to initialize tutor. Please check the JSON file path and concept key.")