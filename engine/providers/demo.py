"""Local development only. Exercise real session tools without a tutor credential."""

import asyncio
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..study import LessonStudy

from .decisions import hosted
from .usage import WINDOW

from ..settings import CHECK

PORT = 8789 if CHECK else 8788


class DemoTutor:
    model = "demo"
    window = WINDOW

    def __init__(self, account):
        self.account = account
        self.turn = 0
        self.study: "LessonStudy | None" = None

    async def decide(self, previous, current):
        token = await asyncio.to_thread(self.account.token)
        return await hosted(f"http://127.0.0.1:{PORT}", token, previous, current)

    async def review(self, history, suffix, *, on_phrase=None, on_tool=None, mode="automatic"):
        # Same tool and cancellation path as a live review. Never forward tutor input.
        request = json.loads(suffix)
        if request.get("activity_submission"):
            if request["activity_submission"]["event"]=="discuss":
                return {"text":"What does each row of squares represent?", "calls":[]}
            answers = dict(request["activity_submission"]["answers"])
            text = ("Correct. What happens if the height doubles?" if answers.get("area") == "12"
                    else "The rectangle is four units wide and three high. Which operation gives its area?")
            return {"text":text,"calls":[]}
        if request["trigger"] == "snapshot":
            return {"text": "I can see the shared paper." if request["observation_id"]
                    else "Can you show the paper again?", "calls": []}
        if request["trigger"] != "direct":
            return {"text": "", "calls": []}
        # Give the developer time to inspect and interrupt the simulated turn.
        self.turn += 1
        if request["capture_available"] and "look again" in request["question"].lower():
            return {"text": "", "calls": [{"id": f"refresh-{self.turn}",
                                          "name": "take_screenshot", "args": {}}]}
        if self.study and self.study.course:
            for kind, (title,listener,html,text) in DEMO_ACTIVITIES.items():
                if kind in request["question"].lower():
                    return {"text":text, "calls":[{
                        "id":f"activity-{self.turn}", "name":"create_artifact", "args":{
                            "title":title, "kind":kind, "description":"Geometry practice.",
                            "listener":listener, "html":html}}]}
        drawing = self.turn == 1 and not any(item.get("role") == "assistant" for item in history)
        if drawing and on_tool:
            on_tool("write_artifact")
        await asyncio.sleep(1.5)
        if drawing:
            return {
                "text": "In this example, what should you multiply by three?",
                "calls": [
                    {"id": "demo-page", "name": "manage_page",
                     "args": {"page_id": "example", "title": "Demo · Distribution"}},
                    {"id": "demo-math", "name": "write_artifact",
                     "args": {"page_id": "example", "block_id": "problem", "expected_revision": 0,
                              "format": "latex", "source": "3(x + 2) = 21"}},
                ],
            }
        text = "Try multiplying each term inside the parentheses by three."
        if on_phrase:
            on_phrase(text)
        return {"text": text, "calls": []}


DEMO_QUIZ = """
<svg viewBox="0 0 340 164" width="340" aria-label="Rectangle with width four and height three">
 <rect x="90" y="12" width="160" height="120" fill="#edf3ed" stroke="#295e58" stroke-width="2"/>
 <path d="M130 12v120 M170 12v120 M210 12v120 M90 52h160 M90 92h160" stroke="#98b6ac" fill="none"/>
 <text x="170" y="155" text-anchor="middle">4</text><text x="70" y="78">3</text>
</svg>
<fieldset><legend>What is the area in square units?</legend>
<label><input type="radio" name="area" value="7">7</label>
<label><input type="radio" name="area" value="12">12</label>
<label><input type="radio" name="area" value="14">14</label>
</fieldset>"""

# The isolated demo has no upstream model. These fixtures use the same creation,
# rendering and submission path as a live lesson.
RECTANGLE = DEMO_QUIZ.split("<fieldset>")[0]
DEMO_ACTIVITIES = {
    "quiz": ("Area of a rectangle", "submit", DEMO_QUIZ, "Try the rectangle question and submit your answer."),
    "diagram": ("Area and side lengths", "discuss", RECTANGLE,
                "How many unit squares fit inside the rectangle?"),
    "flashcards": ("Geometry vocabulary", "none", """
        <section style="text-align:center">
          <h2 id="term">Area</h2>
          <p id="definition" hidden>The space inside a shape, measured in square units.</p>
          <button id="flip">Flip</button> <button id="next">Next card</button>
        </section>
        <script>
          const cards=[['Area','The space inside a shape, measured in square units.'],
                       ['Perimeter','The distance around a shape.']];
          let i=0;
          const back=document.querySelector('#definition');
          document.querySelector('#flip').onclick=()=>back.hidden=!back.hidden;
          document.querySelector('#next').onclick=()=>{
            i=1-i;
            document.querySelector('#term').textContent=cards[i][0];
            back.textContent=cards[i][1];
            back.hidden=true;
          }
        </script>""", "Try defining each term before you flip the card."),
    "animation": ("Building a rectangle", "discuss", """
        <svg viewBox="0 0 300 180" width="360" aria-label="Adding rows of four squares">
          <g id="cells" fill="#e0ede3" stroke="#295e58"></g>
        </svg>
        <output></output> <button id="play">Play</button> <button id="reset">Restart</button>
        <script>
          const cells=document.querySelector('#cells'),play=document.querySelector('#play');
          let n=0,timer;
          function pause(){clearInterval(timer);timer=null;play.textContent='Play'}
          function step(){
            const r=document.createElementNS('http://www.w3.org/2000/svg','rect');
            r.setAttribute('x',50+(n%4)*50);r.setAttribute('y',15+Math.floor(n/4)*50);
            r.setAttribute('width',50);r.setAttribute('height',50);cells.appendChild(r);
            document.querySelector('output').textContent=++n+' / 12';
            if(n===12)pause()
          }
          function reset(){pause();cells.replaceChildren();n=0;step()}
          play.onclick=()=>{if(timer)return pause();if(n===12)reset();
            if(matchMedia('(prefers-reduced-motion: reduce)').matches)return step();
            timer=setInterval(step,500);play.textContent='Pause'}
          document.querySelector('#reset').onclick=reset;
          reset()
        </script>""", "Watch the rows fill in. How many squares are in each row?")
}
