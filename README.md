# AI-Driven Interactive Science Tutor — Acids & Bases Simulation Lab

This project is an **AI-powered adaptive learning system** that teaches students concepts from **Acids, Bases, and Neutralization** using an interactive **virtual chemistry laboratory**.  
The learning experience is driven by a **multi-agent teaching pipeline** that **explains concepts, demonstrates simulations, assigns tasks, and evaluates students automatically**.

---

## Key Features

### Intelligent Tutor Agents
The system runs an **LLM-based tutor** that:
- Asks the student for their **learning level** (Beginner / Intermediate / Advanced)
- Chooses relevant **topics and sequence**
- Demonstrates a **guided simulation**
- Assigns a **hands-on task**
- Collects student submission and **auto-grades** the result

### Real-Time pH Simulation Lab
The web-based virtual lab allows students to:
- Adjust **pH** and observe **color + ion changes**
- Add **acid or base drops** and watch neutralization happen
- Observe changes in:
  - pH value
  - Volume (mL)
  - Net ions (H⁺ / OH⁻)
- Use preset real-world liquids like **lemon juice, vinegar, soap, milk, bleach**, etc.

### Pedagogical Multi-Agent Workflow
The project uses a **LangGraph-powered tutor state machine** that cycles through:

| Step | Agent Role | What It Does |
|------|------------|---------------|
| 1 | Lesson Planner | Chooses concepts based on level |
| 2 | Instructor | Teaches + explains concept |
| 3 | Demonstrator | Runs locked simulation demo |
| 4 | Task Creator | Generates activity & criteria |
| 5 | Evaluator | Grades student submission |

## Repository Structure
```
/project-root
│
├── main_tutor.py       # Entry point + orchestration loop
├── tutor_graph.py      # LangGraph multi-agent nodes & routing logic
├── tutor_server.py     # Flask backend + browser launcher + API endpoints
│
├── templates/
│   └── simulation.html   # Interactive pH lab + event handlers + chem logic
│
├── 2.json              # Knowledge base for lesson grounding (NCERT-like)
```

## High Level Architecture
```
+------------------+          +---------------------------+          +-------------------------+
|  main_tutor.py   | <----->  |     tutor_graph.py        | <----->  |     2.json (KB)         |
|                  |          |  (LangGraph workflow)     |          |  Concept Textbook Data  |
+---------+--------+          +--------------+------------+          +-------------+-----------+
          |                                      |                                 |
          |                                      |                                 |
          v                                      v                                 |
+---------+--------+                     +-------+--------+                        |
| tutor_server.py  |  <----------------> | browser window | (simulation.html) <----+
| Flask backend    | JS posts submission | user plays lab |
+------------------+                     +----------------+
```
## Tutor State Machine Flow (Developer View)
1️⃣ Initialize → load KB → choose topic

2️⃣ plan_lesson node → returns ordered lesson plan

3️⃣ instruct_topic node → generates explanation + demo params

4️⃣ tutor_server.launch_simulation() opens read-only demonstration

5️⃣ Wait for close event → mark demo complete

6️⃣ create_task node → generate task + success criteria

7️⃣ Launch interactive lab → wait for /submit_task

8️⃣ assess_submission → grade based on criteria

9️⃣ Loop until lesson complete or agent concludes

## Start tutor + server
python3 main_tutor.py

## Current Issues / Known Bugs
1. Agent Looping After Demonstration Phase
- Status: Critical – requires workflow fix
- Symptoms: After the demonstration (read-only simulation) completes, the tutor agent does not transition to the task-creation or assessment node. Instead, it loops back into the explanation/demonstration phase, causing an infinite cycle.
- Suspected Root Cause: The interrupt handler or event signal that should transition the agent out of demo mode is not properly resolving.
- The issue is likely around:
  - The interrupt node or transition condition in tutor_graph.py
  - The event wait / release logic in main_tutor.py and/or tutor_server.py
  - The demo completion callback (/close route) does not update the internal graph state before re-evaluation.
2. Litmus Indicators Not Visible in Simulation UI
- Status: UI bug – needs CSS or DOM fix
- Symptoms: Both red and blue litmus strips do not appear or render visually. pH changes may still update logically, but UI is not reflecting indicator color.
- Suspected Root Cause:
  - CSS stacking, incorrect DOM id reference, or style collision
  - Potential issue with z-index, display, opacity, or background not updating
  - The .litmus.paper class or inline styles might be overridden by container styling
