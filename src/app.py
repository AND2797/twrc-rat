from flask import Flask, render_template

from risk_scoring import assess

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html", **assess())


if __name__ == "__main__":
    app.run(debug=True, port=8000)  # 5000 is taken by macOS AirPlay receiver
