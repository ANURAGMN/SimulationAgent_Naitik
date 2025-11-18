import json
from typing import TypedDict, Annotated, List
from langchain_ollama.chat_models import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import operator

# --- 1. Define the State ---
print("Defining TutorState...")

class TutorState(TypedDict):
    active_phase: str
    simulation_context: str
    student_level: str
    lesson_plan: List[str]
    current_topic_index: int
    simulation_params: dict
    current_task_criteria: str
    student_submission: dict
    last_assessment_result: str
    lesson_is_complete: bool
    conversation_history: Annotated[list, operator.add]

# --- 2. Initialize the LLMs ---
print("Initializing LLMs...")
llm = ChatOllama(model="mya-llama3", temperature=0)
json_llm = ChatOllama(model="mya-llama3", format="json", temperature=0)

# --- 3. Define the Specialist Agent Nodes (WITH UPGRADED PROMPTS) ---

# Node 1: The "Curriculum Designer"
def pedagogical_planner_node(state: TutorState) -> dict:
    """
    Agent 1: Pedagogical Planner
    Role: Creates a lesson plan based on the student's level and the provided textbook context.
    """
    print("--- Node: pedagogical_planner_node ---")
    
    # --- UPGRADED PROMPT ---
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         """
You are an expert curriculum designer for a middle school science class. 
Your goal is to create a concise, step-by-step lesson plan for a student based on their skill level and the provided textbook data.
You will be given the student's level and a detailed `TEXTBOOK_DATA` block.

You MUST output a JSON object with a single key "lesson_plan".
The "lesson_plan" value must be a list of 3-4 short, descriptive topic strings.
The topics must be in a logical learning order and derived *directly* from the provided `TEXTBOOK_DATA`,
especially from sections like "Key Topics from the Textbook" or "Relation Between Sub-Concepts".

Example for a "Beginner" level, based on the provided data:
{{
  "lesson_plan": [Define 'Acid' and demonstrate the blue litmus test, Define 'Base' and demonstrate the red litmus test, Identify a 'Neutral' solution]
}}
"""),
        ("human", 
         """
Here is the context:
STUDENT LEVEL: {student_level}
TEXTBOOK_DATA: {simulation_context} 

Please generate the lesson plan based *only* on the provided textbook data.
""")
    ])
    
    chain = prompt | json_llm | JsonOutputParser()
    plan = chain.invoke({
        "student_level": state["student_level"],
        "simulation_context": state["simulation_context"]
    })
    
    print(f"Generated lesson plan: {plan['lesson_plan']}")
    return {"active_phase": "planning", "lesson_plan": plan["lesson_plan"]}



# Node 2: The "Lab Demonstrator"
def simulation_instructor_node(state: TutorState) -> dict:
    """
    Agent 2: Simulation Instructor
    Role: Teaches a single topic by generating an explanation and simulation parameters
          that are *both* grounded in the provided context.
    """
    print("--- Node: simulation_instructor_node ---")
    
    topic = state["lesson_plan"][state["current_topic_index"]]
    
    # --- UPGRADED PROMPT ---
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         """
You are a friendly and encouraging science tutor. 
Your goal is to teach a single topic by demonstrating it in a simulation.
You will be given a `CONTEXT` (which contains detailed TEXTBOOK_DATA and a list of AVAILABLE_SIMULATION_PARAMETERS) and the specific `TOPIC_TO_TEACH`.

You must perform two steps:
1.  Read the `TEXTBOOK_DATA` to find the key information, definition, or process for the `TOPIC_TO_TEACH`. (e.g., look at the 'Description', 'Working', or 'Intuition / Logical Flow' sections).
2.  Design a simulation demonstration that illustrates this key information, using *only* the `AVAILABLE_SIMULATION_PARAMETERS`.
3.  Generate an `explanation_text` that references *both* the textbook concepts and what the student is seeing in the simulation.

**Crucial Rule:** This is a demonstration, so the simulation must be read-only. You MUST include `"is_interactive": "false"` in your `simulation_params`.

You MUST output a JSON object with two keys:
1.  `explanation_text`: A clear, simple explanation for the student, grounded in the textbook data.
2.  `simulation_params`: The exact JSON parameters to set up the simulation for the demonstration.

**Example Output:**
{{
  "explanation_text": "As the textbook's 'Description' says, 'Acids turn blue litmus paper red.' Let's test this! I've set the simulation to a pH of 2.0, which is a strong acid. Notice in the simulation how the blue litmus paper turns red, just as we learned!",
  "simulation_params": {{
    "ph_value": 2.0,
    "beaker_volume": 50,
    "add_type": "acid",
    "add_conc": 0.1,
    "drop_vol": 0.5,
    "is_interactive": "false"
  }}
}}
"""),
        ("human", 
         """
CONTEXT:
{simulation_context}

TOPIC_TO_TEACH: {topic}

Please generate the explanation and simulation parameters.
""")
    ])
    
    chain = prompt | json_llm | JsonOutputParser()
    response = chain.invoke({
        "topic": topic,
        "simulation_context": state["simulation_context"] # Pass the full context
    })
    
    return {
        "active_phase": "demonstration",
        "conversation_history": [("ai", response["explanation_text"])],
        "simulation_params": response["simulation_params"]
    }


# Node 3: The "Examiner" (Task Creator)
def task_creation_node(state: TutorState) -> dict:
    """
    Agent 3: Task Creator
    Role: Creates a hands-on task for the student, grounded in the textbook topic.
    """
    print("--- Node: task_creation_node ---")
    
    topic = state["lesson_plan"][state["current_topic_index"]]
    
    # --- UPGRADED PROMPT ---
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         """
You are a practical science teacher. 
Your goal is to create a hands-on task for a student who was just taught a specific topic from their textbook.
You will be given the `CONTEXT` (textbook data and simulation parameters) and the `TOPIC_JUST_TAUGHT`.

You must output three things:
1.  `task_instructions`: A clear, one-sentence task for the student to perform, based on the topic.
2.  `simulation_params`: The initial simulation parameters for their task. This *MUST* include `"is_interactive": "true"` to unlock the controls.
3.  `success_criteria`: A simple, logical rule in plain English for another AI agent to use for grading. This rule must be based on the textbook concepts.

**Example Output:**
{{
  "task_instructions": "Your turn! The textbook says bases turn red litmus blue. Use the simulation to create a basic solution that proves this.",
  "simulation_params": {{
    "ph_value": 7.0,
    "beaker_volume": 100,
    "add_type": "base",
    "add_conc": 0.1,
    "drop_vol": 0.5,
    "is_interactive": "true"
  }},
  "success_criteria": "The task is correct if the student's final 'ph_value' is greater than 7.5."
}}
"""),
        ("human", 
         """
CONTEXT: {simulation_context}
TOPIC_JUST_TAUGHT: {topic}

Please create a task.
""")
    ])
    
    chain = prompt | json_llm | JsonOutputParser()
    response = chain.invoke({
        "topic": topic,
        "simulation_context": state["simulation_context"]
        })
    
    return {
        "active_phase": "task",
        "conversation_history": [("ai", response["task_instructions"])],
        "simulation_params": response["simulation_params"],
        "current_task_criteria": response["success_criteria"]
    }


# Node 4: The "Assessor" (Task Grader)
def assessment_grading_node(state: TutorState) -> dict:
    """
    Agent 4: Assessment Grader
    Role: Evaluates the student's submission against the success criteria.
    """
    print("--- Node: assessment_grading_node ---")
    
    criteria = state["current_task_criteria"]
    submission = state["student_submission"]
    
    # This prompt is generic and does not need to change.
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         """
You are a fair, friendly, and helpful teaching assistant. 
Your job is to grade a student's simulation work based on a given rule.
You will be given the "Success Criteria" for a task and a JSON string of the "Student's Submission".

You MUST output a JSON object with two keys:
1.  `result`: A single word: "correct" or "incorrect".
2.  `feedback`: A friendly and encouraging message for the student. If they were incorrect, gently guide them on what to try next (e.g., "That's a good try, but a pH of 9 is only a weak base. Try..."). If they were correct, praise them.
"""),
        ("human", 
         """
SUCCESS CRITERIA: {criteria}
STUDENT'S SUBMISSION: {submission}

Please assess the submission.
""")
    ])
    
    chain = prompt | json_llm | JsonOutputParser()
    
    response = chain.invoke({
        "criteria": criteria,
        "submission": json.dumps(submission) # Convert dict to JSON string
    })
    
    new_index = state["current_topic_index"]
    if response["result"] == "correct":
        new_index += 1
        
    return {
        "active_phase": "assessment",
        "conversation_history": [("ai", response["feedback"])],
        "last_assessment_result": response["result"],
        "current_topic_index": new_index 
    }


# Node 5: A simple utility node to check if the lesson is done
def check_lesson_complete_node(state: TutorState) -> dict:
    """
    Utility Node: Checks if all topics in the lesson plan have been taught.
    """
    print("--- Node: check_lesson_complete_node ---")
    
    if state["current_topic_index"] >= len(state["lesson_plan"]):
        return {"lesson_is_complete": True}
    else:
        return {"lesson_is_complete": False}

# --- 4. Define the Graph Workflow (The "Supervisor") ---

def build_graph():
    """
    Builds the multi-agent graph, connecting all the nodes and defining
    the conditional logic for the pedagogical loop.
    """
    workflow = StateGraph(TutorState)
    
    print("Building graph: Adding nodes...")

    workflow.add_node("plan_lesson", pedagogical_planner_node)
    workflow.add_node("instruct_topic", simulation_instructor_node)
    workflow.add_node("create_task", task_creation_node)
    workflow.add_node("assess_submission", assessment_grading_node)
    workflow.add_node("check_lesson_complete", check_lesson_complete_node)

    workflow.set_entry_point("plan_lesson")

    workflow.add_edge("plan_lesson", "instruct_topic")
    workflow.add_edge("create_task", "assess_submission")
    workflow.add_edge("instruct_topic", "create_task")
    workflow.add_edge("instruct_topic", "instruct_topic")  # self-loop allowed
    workflow.add_edge("assess_submission", "instruct_topic")
    workflow.add_edge("assess_submission", "check_lesson_complete")
    workflow.add_edge("check_lesson_complete", "instruct_topic")
    workflow.add_edge("check_lesson_complete", END)


    

# Conditional router: after instruct_topic, move to create_task if demo_completed_for matches the topic.

    # --- Define routing after instruct_topic ---
    def after_demo_router(state: TutorState) -> str:
        sim = state.get("simulation_params", {}) or {}
        print(f"[Router] after_demo_router called. is_interactive={sim.get('is_interactive')}")

        # Prefer explicit flag (set by main_tutor.py)
        if state.get("demo_observed", False):
            print("[Router] demo_observed flag found → advancing to create_task")
            state["demo_observed"] = False  # consume once
            return "create_task"

        # Fallback: check conversation history for '(Demo observed and closed)'
        conv = state.get("conversation_history", []) or []
        if any(isinstance(m, (list, tuple)) and m[0] == "human" and "(Demo observed and closed)" in m[1] for m in conv):
            print("[Router] Found '(Demo observed and closed)' in history → advancing to create_task")
            return "create_task"

        # Fallback: use simulation_params
        flag = str(sim.get("is_interactive", "")).lower()
        if flag == "false":
            print("[Router] Still in demo (is_interactive=false) → stay on instruct_topic")
            return "instruct_topic"
        elif flag == "true":
            print("[Router] Simulation is interactive (is_interactive=true) → create_task")
            return "create_task"
        else:
            print("[Router] Unrecognized flag → default to instruct_topic")
            return "instruct_topic"



    workflow.add_conditional_edges(
        "instruct_topic",
        after_demo_router,
        {
            "create_task": "create_task",
            "instruct_topic": "instruct_topic"
        }
    )


    def after_assessment_router(state: TutorState) -> str:
        if state["last_assessment_result"] == "incorrect":
            return "re_teach_topic"
        else:
            return "check_if_complete"

    workflow.add_conditional_edges(
        "assess_submission",
        after_assessment_router,
        {
            "re_teach_topic": "instruct_topic",
            "check_if_complete": "check_lesson_complete"
        }
    )
    
    def after_completeness_check_router(state: TutorState) -> str:
        if state["lesson_is_complete"]:
            return "end"
        else:
            return "continue_lesson"
            
    workflow.add_conditional_edges(
        "check_lesson_complete",
        after_completeness_check_router,
        {
            "continue_lesson": "instruct_topic", 
            "end": END
        }
    )
    
    print("Compiling graph with interrupt...")

    # ✅ Create MemorySaver with non-empty defaults
    memory = MemorySaver()
    DEFAULT_THREAD_ID = "student-session-1"
    DEFAULT_NS = "main-session"

    # Pre-seed both levels of storage
    memory.storage[DEFAULT_THREAD_ID] = {DEFAULT_NS: {}}

    # ✅ Define a fixed checkpoint config for LangGraph to persist
    default_checkpoint_config = {
        "configurable": {
            "thread_id": DEFAULT_THREAD_ID,
            "checkpoint_ns": DEFAULT_NS
        }
    }

    # ✅ Compile the graph
    compiled_app = workflow.compile(
        checkpointer=memory,
        interrupt_after=["instruct_topic", "create_task"],
    )

    # 🧠 Critical patch:
    # Force the compiled graph to *always use* our default checkpoint config.
    compiled_app.checkpoint_config = default_checkpoint_config

    # ✅ Monkey-patch its internal checkpointer to always return our config
    # (Prevents LangGraph from replacing it with empty strings)
    def patched_get_tuple(self, config):
        cfg = config or default_checkpoint_config
        thread_id = cfg["configurable"].get("thread_id", DEFAULT_THREAD_ID)
        checkpoint_ns = cfg["configurable"].get("checkpoint_ns", DEFAULT_NS)
        self.storage.setdefault(thread_id, {}).setdefault(checkpoint_ns, {})
        return None  # behave as if empty (no previous checkpoints)

    memory.get_tuple = patched_get_tuple.__get__(memory, MemorySaver)

    compiled_app.checkpointer = memory
    print("✓ Graph compiled successfully with persistent checkpoint defaults.")
    return compiled_app


# --- Example of how to run the graph (for testing) ---
if __name__ == "__main__":
    
    app = build_graph()
    
    print("\n--- AGENT GRAPH STRUCTURE (MERMAID) ---")
    print(app.get_graph().draw_mermaid())
    print("\nGraph 'tutor_graph.py' is valid and compiled.")