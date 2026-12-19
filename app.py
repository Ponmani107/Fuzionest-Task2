"""Flask web server for the Policy Assistant (RAG + Two-Agent Verification)."""

from flask import Flask, jsonify, render_template, request

from agents import run_policy_assistant

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True


@app.route("/")
def index():
    """Serve the Policy Assistant HTML/CSS/JS frontend."""
    return render_template("index.html")


@app.route("/ask", methods=["POST"])
def ask():
    """Run the RAG + Two-Agent Verification pipeline for a user question."""
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Please enter a question."}), 400

    try:
        result = run_policy_assistant(question)
        return jsonify(result)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except Exception as err:
        return jsonify({"error": str(err)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
