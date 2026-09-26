#!/usr/bin/env python3
"""Editable diagram sources for the engineering overview. Standard library only.

Palette and typography: ergane-floor/assets/dashboard.css (operator dashboard),
not the older report.css theme. Run from any directory to regenerate SVGs.
"""
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent
DARK = dict(bg='#131718', panel='#1b2021', deep='#161b1c', line='#303738', ink='#eeeae1', muted='#9ba7a8', faint='#788788', amber='#d6aa6d', green='#8ab59e', red='#e39986')
# Inline SVGs inherit the overview's active theme; standalone files retain dark fallbacks.
C = {key: f"var(--{'text' if key == 'ink' else key},{value})" for key, value in DARK.items()}

class Diagram:
    def __init__(self, title, desc, h):
        self.h = h
        self.parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {h}" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>
<defs>''']
        for key in ('amber', 'green', 'red', 'muted'):
            self.parts.append(f'<marker id="{key}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="{C[key]}"/></marker>')
        self.parts += ['</defs>', f'''<style>text{{font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:{C['ink']}}}.mono{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}} .edge{{fill:none;stroke-width:1.8;stroke-linejoin:round}}</style>''', f'<rect width="1100" height="{h}" rx="8" fill="{C["bg"]}"/>']
        self.text(30, 35, title, 22)
    def text(self, x, y, text, size=16, color='ink', anchor='start', mono=False):
        cls = ' class="mono"' if mono else ''
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" style="fill:{C.get(color,color)}" text-anchor="{anchor}"{cls}>{escape(text)}</text>')
    def box(self,x,y,w,h,title,lines=(),tone='line',fill='panel',title_size=18):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{C[fill]}" stroke="{C[tone]}"/>')
        self.text(x+17,y+29,title,title_size, 'ink' if tone=='line' else tone)
        for i,line in enumerate(lines): self.text(x+17,y+53+i*20,line,14,'muted')
    def lane(self,x,y,w,h,label):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{C["deep"]}" stroke="{C["line"]}"/>')
        self.text(x+16,y+24,label,12,'muted',mono=True)
    def path(self,d,tone='amber',dash=False):
        self.parts.append(f'<path d="{d}" class="edge" stroke="{C[tone]}" marker-end="url(#{tone})"'+(' stroke-dasharray="7 5"' if dash else '')+'/>')
    def note(self,y,lines):
        for i,line in enumerate(lines): self.text(30,y+21*i,line,14,'muted')
    def save(self,name):
        (OUT/name).write_text('\n'.join(self.parts)+ '\n</svg>\n')

# 01 — Human approval is a substantial phase, not a small connecting arrow.
d=Diagram('From an idea to production software', 'The operator and an agent shape an idea, author the specification trio, and review and refine it. The human personally approves the reviewed specifications before they become ready. The roadmap schedules eligible work. Ergane implements, verifies, repairs, and integrates code. The operator evaluates the result and develops further specifications. A prototype is an early milestone in the same evolving codebase.', 720)
d.lane(20,65,1060,165,'DEVELOP THE INTENT AND THE SPECIFICATION')
d.box(40,110,215,95,'Idea',('Problem and constraints','Human + operator agent'))
d.box(305,110,215,95,'Scope and design',('Acceptance criteria','Architecture, boundaries'))
d.box(570,110,215,95,'Author the trio',('spec.md · plan.md','tasks.md'))
d.box(835,110,225,95,'Review and refine',('Design review + revision','Mechanical validation'))
for a,b in [(255,305),(520,570),(785,835)]: d.path(f'M {a} 157 H {b}')
d.path('M 947 205 V 263 H 160 V 310')
d.text(550,252,'Refine until the work is ready for a decision',14,'muted','middle')
d.box(40,310,245,115,'Human approval',('You inspect the reviewed trio','and authorize execution.'),'amber')
d.box(390,310,280,115,'Ready → roadmap',('Dependencies + capacity','determine eligible dispatch.'))
d.box(775,310,285,115,'Build, verify, integrate',('Parallel agents and bounded repair','Quality gates, judgment, landing'))
d.path('M 285 367 H 390'); d.path('M 670 367 H 775')
d.text(328,351,'ready',12,'amber','middle',True)
d.path('M 917 425 V 505')
d.box(660,505,400,95,'An evolving product',('Prototype → successive increments → production','Same codebase and delivery workflow'),'green')
d.box(40,505,490,95,'Evaluate the result and define the next increment',('Strengthen functionality, acceptance criteria, and operations.','Return to specification development as the product matures.'))
d.path('M 660 552 H 530','green')
d.note(650,['The review is the authorization boundary. Helper tools can support it; the human decision is the essential step.', 'Production readiness depends on the requirements and evidence for the product being built.'])
d.save('01-idea-to-production.svg')

# 02 — Explicit workflow vs activity vs external state boundaries.
d=Diagram('Where Temporal sits in the system', 'A Temporal Schedule starts the RoadmapWorkflow. The roadmap starts EpicWorkflow children. Epics use child QuestionWorkflow and EscalationWorkflow executions for human interaction. These are the four registered workflow types. Activities perform external effects, including agent runs, verification, Git and forge integration. Git, SQLite, worktrees and artifacts remain external state. CLI and web controls interact with workflows through supported query and control interfaces.', 820)
d.box(30,80,230,85,'Temporal Schedule',('Starts roadmap runs',),'amber')
d.box(350,80,310,85,'RoadmapWorkflow',('Selects eligible ready specifications',),'amber')
d.box(775,80,295,85,'Operator · CLI / web',('Queries, answers, authorized control',))
d.path('M 260 122 H 350');d.path('M 775 122 H 660','muted')
d.lane(30,215,1040,280,'TEMPORAL WORKFLOWS / DURABLE COORDINATION')
d.box(60,278,280,120,'EpicWorkflow',('Work graph and node lifecycle','Dispatch, verification, landing','Semantic repair and escalation'),'amber')
d.box(455,270,270,90,'QuestionWorkflow',('Question, answer, deadline',))
d.box(770,270,270,90,'EscalationWorkflow',('Choices, answer, expiry',))
d.path('M 505 165 V 190 H 200 V 278')
d.text(302,185,'child epic executions',13,'amber')
d.path('M 340 313 H 455');d.path('M 340 375 H 420 V 240 H 905 V 270')
d.text(442,229,'child workflows for human interaction',13,'amber')
d.text(460,407,'Four registered workflow types',17,'ink')
d.text(460,434,'Workflow history, timers and recorded activity outcomes',14,'muted')
d.text(460,455,'remain part of durable orchestration.',14,'muted')
d.path('M 200 398 V 545')
d.text(210,525,'activities',13,'amber',mono=True)
d.box(30,545,1040,105,'Activity workers',('Run coding agents · execute gates and judge calls · operate Git/worktrees · integrate with forge', 'Activity code performs I/O. Agent runners use configured model providers and credential routes.'))
d.path('M 255 650 V 700');d.path('M 815 650 V 700')
d.box(30,700,455,90,'External execution',('Agent processes · model providers · forge',))
d.box(555,700,515,90,'External state',('Git · SQLite records · worker files · artifacts',))
d.save('02-temporal-topology.svg')

# 03 — Illustrative dependency graph, two kinds of readiness.
d=Diagram('Dependencies determine what can run together', 'Illustrative four-node work graph. Story A supplies shared code and must merge before either B or C starts. B and C may run in parallel subject to available capacity. Story D requires C to be merged and B to have passed verification. Solid edges mean merge prerequisites and dashed edges mean verification prerequisites; a verification edge does not provide source code.', 570)
d.text(30,69,'ILLUSTRATIVE GRAPH / NO PROJECT OR RECORDED RUN',12,'muted',mono=True)
d.box(40,220,220,110,'A · shared contract',('Define a reusable interface','Land the common code'),'green')
d.box(415,120,245,110,'B · independent check',('Validate behavior','Can run alongside C'))
d.box(415,325,245,110,'C · implementation',('Use the shared contract','Can run alongside B'))
d.box(825,220,235,110,'D · integrate',('Needs C’s landed code','and B’s passing result'))
d.path('M 260 252 H 335 V 175 H 415','green')
d.path('M 260 297 H 335 V 380 H 415','green')
d.path('M 660 175 H 750 V 252 H 825','amber',True)
d.path('M 660 380 H 750 V 298 H 825','green')
d.text(280,205,'merged',12,'green',mono=True)
d.text(280,353,'merged',12,'green',mono=True)
d.text(716,153,'verified',12,'amber',mono=True)
d.text(716,414,'merged',12,'green',mono=True)
d.path('M 40 477 H 105','green');d.text(118,482,'Merge dependency',14,'muted')
d.path('M 360 477 H 425','amber',True);d.text(438,482,'Verification dependency',14,'muted')
d.note(527,['Eligible work still needs a free execution slot. A passing dependency does not supply its unmerged code.'])
d.save('03-dependency-graph.svg')

# 04 — Semantic repair separated from infrastructure retry.
d=Diagram('Bounded repair and human escalation', 'Ordinary implementation attempts run with verification and failure feedback. The ordinary attempt budget is configurable; the inspected configuration uses two attempts. If configured, the closer persona is the next coding rung. Verification still applies. The debugger diagnoses and repairs, followed by verification. Unresolved work escalates for an operator decision, such as retry, park or stop where offered. Passing changes leave the ladder for landing. Infrastructure retries are separate from this semantic ladder.', 780)
d.text(30,71,'SEMANTIC REPAIR / FEEDBACK CHANGES THE NEXT ATTEMPT',12,'muted',mono=True)
d.box(45,105,560,100,'Ordinary implementation attempts',('Implement → verify → failure feedback → next attempt','Bounded budget; current configuration: 2 ordinary attempts'))
d.box(45,265,560,100,'Optional closer persona',('Another configured coding rung after ordinary attempts','Still subject to verification; this rung can be absent'))
d.box(45,425,560,100,'Debugger',('Diagnose the failure, attempt repair, then verify','Carry the recorded failure evidence into the repair'))
d.box(45,585,560,100,'Human escalation',('Present the evidence and the available decision choices','Retry, park, or stop where that escalation offers them'),'red')
d.path('M 325 205 V 265');d.text(337,240,'budget exhausted',13,'amber')
d.path('M 325 365 V 425');d.text(337,400,'unresolved / closer absent',13,'amber')
d.path('M 325 525 V 585','red');d.text(337,560,'unresolved',13,'red')
d.box(785,250,275,115,'Landing path',('Passing changes proceed','to integration checks','and landing.'),'green')
d.path('M 605 155 H 690 V 307 H 785','green')
d.path('M 605 315 H 690','green')
d.path('M 605 475 H 690 V 307','green')
d.text(704,218,'verification',13,'green');d.text(704,238,'passes',13,'green')
d.box(735,455,325,205,'Separate: infrastructure retry',('Recover an interrupted activity','according to retry policy.','','This is not a stronger model,','a new persona, or another rung.','Semantic repair is a workflow','decision about failed work.'))
d.note(739,['Landing has its own failure and recovery handling. A verification pass is evidence, not a production guarantee.'])
d.save('04-repair-ladder.svg')

# 05 — Recovery is coordination plus explicit handling of external effects.
d=Diagram('Recovering from worker loss', 'Illustrative sequence for a long-running agent activity. Temporal records the activity schedule. A worker starts an agent and emits heartbeats. After worker loss, the heartbeat timeout is detected and eligible activity re-execution is scheduled according to retry policy. Ergane checks external process, worktree, session and evidence state, reaps the recorded prior process group, and relaunches in the preserved worktree. This requires access to that worker state; it does not resume the old agent session. Verification follows recovery. Workflow history and durable timers do not make external files or side effects exactly-once.', 740)
for x,title in [(170,'Temporal'),(545,'Worker / activity'),(930,'External state')]:
    d.text(x,95,title,18,'amber','middle')
    d.parts.append(f'<path d="M {x} 114 V 570" stroke="{C["line"]}" stroke-dasharray="4 6"/>')
d.path('M 170 145 H 545');d.text(187,133,'Schedule activity',15)
d.path('M 545 204 H 930');d.text(562,192,'Start agent · worktree · session',15)
d.path('M 545 261 H 170','muted');d.text(187,248,'Heartbeat while the activity runs',15,'muted')
d.parts.append(f'<circle cx="545" cy="308" r="12" fill="{C["bg"]}" stroke="{C["red"]}"/><path d="M 539 302 L 551 314 M 551 302 L 539 314" stroke="{C["red"]}" stroke-width="2"/>')
d.text(568,313,'Worker lost',15,'red')
d.text(187,358,'Heartbeat timeout detected',15,'amber')
d.path('M 170 403 H 545');d.text(187,391,'Retry policy permits re-execution',15)
d.path('M 545 459 H 930');d.text(562,447,'Check process / session / files',15)
d.path('M 930 510 H 545','muted');d.text(562,498,'Reap orphan; relaunch in existing worktree',14,'muted')
d.path('M 545 555 H 170','green');d.text(187,542,'Recorded outcome → verification',15,'green')
d.box(30,605,485,100,'Temporal preserves orchestration',('Workflow history · timers · recorded outcomes','An eligible retry resumes the activity contract.'),'amber')
d.box(550,605,520,100,'Ergane handles external execution',('Processes, worktrees, sessions, artifacts and Git effects','Recovery is not an exactly-once side-effect guarantee.'))
d.save('05-worker-recovery.svg')
print('Generated 5 diagrams in', OUT)
