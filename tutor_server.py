from flask import Flask, render_template, request, jsonify
import webbrowser
import threading
import time
import logging
from threading import Event
import json, urllib.parse

submission_event = Event()
close_event = Event()
student_submission = {}

# --- Basic Setup ---
# Disable the default Flask logging to keep the terminal clean for our agent's conversation.
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

# Initialize the Flask web server. This is our communication hub.
app = Flask(__name__)

# This global dictionary will hold the parameters the agent wants to send to the simulation.
# We'll update it before telling the browser to refresh.
simulation_params = {}

# This global dictionary will store the student's submission when it comes back from the lab.
student_submission = {}
# A threading Event to signal when a submission has been received.
submission_event = threading.Event()



@app.route("/simulate")
def simulate():
    params_raw = request.args.get("params", "{}")
    try:
        params = json.loads(params_raw)
        print(f"[TutorServer] Loaded simulation parameters: {params}")
    except Exception:
        params = {}

    # Handle both demonstration and task displays
    explanation = params.get("explanation_text", "")
    task_text = params.get("task_text", "")

    # Pass both to the template
    return render_template("simulation.html", params=params, explanation=explanation, task_text=task_text)



# --- Route 2: The API Endpoint to Receive Student's Work ---
@app.route('/submit_task', methods=['POST'])
def submit_task():
    """
    This API endpoint is where the simulation's JavaScript sends the student's final parameters.
    The agent will later use this data to assess the student's performance.
    """
    global student_submission
    submission_data = request.json or {}
    print(f"\n   (Server: Received submission from simulation: {submission_data})")
    
    # Store the data so the main agent loop can access it.
    student_submission = submission_data
    # Signal the main thread that a submission has arrived.
    submission_event.set()
    
    # Send a confirmation message back to the browser.
    return jsonify({"status": "success", "message": "Submission received!"})


@app.route('/close', methods=['POST'])
def close_demo():
    print("[TutorServer] Received /close from browser")
    close_event.set()
    return jsonify({"status": "success"})


server_started = False

def run_server():
    global server_started
    if server_started:
        print("[tutor_server] Flask server already running.")
        return
    server_started = True
    app.run(port=5000, debug=False, use_reloader=False)


def launch_simulation(params):
    import webbrowser, urllib.parse, json
    query = urllib.parse.quote(json.dumps(params))
    url = f"http://127.0.0.1:5000/simulate?params={query}"
    print(f"[tutor_server] Launching browser → {url}")
    webbrowser.open(url)


# --- Main Execution Block: Simulating the Agent's Behavior ---
if __name__ == '__main__':
    # 1. Start the web server in a background thread.
    server_thread = threading.Thread(target=run_server)
    server_thread.daemon = True
    server_thread.start()
    print("✅ Simulation server started in the background.")
    time.sleep(1) # Give the server a moment to start up.

    # --- SCENARIO 1: AGENT DEMONSTRATION (TEACHING MODE) ---
    print("\n--- AGENT: DEMONSTRATION ---")
    print("Hello! I will now demonstrate what a strong acid looks like.")
    print("Please look at the browser window that opens.")
    input("Press Enter to begin the demonstration...")

    # The agent decides on the parameters for the demonstration.
    demonstration_params = {
        "ph_value": 2.0,
        "beaker_volume": 50,
        "add_type": "acid",
        "add_conc": 0.1,
        "drop_vol": 0.5,
        "is_interactive": "false"  # This locks the controls for the student.
    }
    
    # The agent uses its "tool" to launch the simulation with these parameters.
    launch_simulation(demonstration_params)
    print("✅ Demonstration is live in the browser. Notice the low pH, the red liquid, and that the controls are disabled.")

    # --- SCENARIO 2: STUDENT ASSESSMENT (TEST MODE) ---
    print("\n--- AGENT: ASSESSMENT ---")
    print("Now it's your turn!")
    print("Your task is to create a basic solution with a pH greater than 10.")
    input("Press Enter to start the task...")

    # The agent clears any previous submission and prepares the lab for the student.
    student_submission = {}
    submission_event.clear()

    # The agent decides on the parameters for the assessment.
    assessment_params = {
        "ph_value": 7.0,          # Start at neutral
        "beaker_volume": 100,
        "add_type": "base",       # Default to adding a base
        "add_conc": 0.1,
        "drop_vol": 0.5,
        "is_interactive": "true"   # This unlocks the controls for the student.
    }
    
    # The agent launches the interactive simulation.
    launch_simulation(assessment_params)
    print("✅ The lab is now interactive. Please complete the task and click a 'Submit Task' button in the browser.")
    
    # The main agent loop now waits for the student to submit their work.
    print("   (Agent is waiting for your submission...)")
    submission_event.wait() # This will pause the script until the /submit_task endpoint is called.

    # --- SCENARIO 3: AGENT EVALUATION ---
    print("\n--- AGENT: EVALUATION ---")
    print(f"I have received your submission: {student_submission}")
    
    # The agent's "Assessment" logic would run here.
    final_ph = student_submission.get("ph_value", 7.0)
    if final_ph > 10:
        print("✅ Excellent! Your solution has a pH greater than 10. You have correctly created a basic solution.")
    else:
        print("❌ Not quite. Your final pH was not greater than 10. Let's review the concept of bases again.")

    print("\n--- TUTORIAL COMPLETE ---")
    print("The server is still running. Press Ctrl+C in the terminal to exit.")
    # The script will hang here to keep the server alive for further interaction.
    while True:
        time.sleep(1)