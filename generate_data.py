import csv, random
random.seed(42)
clip = lambda x, lo=0, hi=1: max(lo, min(hi, x))
SEM = "SEM001"
# working days per fortnight: 12 each, minus 8 holidays = 76 days (456 hours)
HOURS = [d * 6 for d in (12, 11, 11, 10, 11, 11, 10)]
THEORY = ["SE", "CN", "AI", "BT", "LR"]
LABS = ["SE_LAB", "CN_LAB", "AI_LAB"]
ACTS = {"Academic": ["Hackathon", "Coding Competition", "Technical Quiz", "Paper Presentation", "Tech Workshop Challenge"],
        "Creative": ["Art Competition", "Poster Design", "Cultural Fest Dance", "Singing Competition", "Photography Contest"],
        "Sports": ["Cricket", "Badminton", "Athletics", "Volleyball", "Chess Tournament"]}

att, ass, eng = [], [], []
def add(sid, sub, kind, atype, fn, marks, maximum, status="Not Applicable"):
    pct = "" if marks == "" else round(marks / maximum * 100, 2)
    ass.append([f"REC{len(ass)+1:04d}", sid, SEM, sub, kind, atype, fn, marks, maximum, pct, status])

# student profiles, shuffled so IDs carry no pattern
profiles = ["strong"] * 16 + ["average"] * 32 + ["declining"] * 9 + ["improving"] * 6 + ["struggling"] * 7
random.shuffle(profiles)
BASE = {"strong": (.85, .91), "average": (.66, .80), "declining": (.66, .80),
        "improving": (.56, .71), "struggling": (.40, .59)}

for i, prof in enumerate(profiles, 1):
    sid = f"STU{i:03d}"
    ab, ar = BASE[prof]
    ab = clip(random.gauss(ab, .06)); ar = clip(random.gauss(ar, .05))
    slope = {"declining": -.07, "improving": .055}.get(prof, 0)
    trend = lambda fn: slope * (fn - 3.5)

    for fn, sh in enumerate(HOURS, 1):
        rate = clip(ar + trend(fn) * .9 + random.gauss(0, .06), .2, 1)
        ah = round(sh * rate)
        att.append([sid, SEM, fn, sh, ah, round(ah / sh * 100, 2)])

    def score(fn, maximum, bias):
        return round(maximum * clip(ab + trend(fn) + bias + random.gauss(0, .08)))
    def task(fn, maximum, bias):
        if random.random() > clip(.4 + .65 * ar + trend(fn), .4, .99):
            return 0, "Not Submitted"
        return score(fn, maximum, bias + .1), "Submitted"

    for sub in THEORY:
        b = random.gauss(0, .06)
        m1, m2 = score(3, 30, b), score(6, 30, b)
        a1, a2, pr = task(2, 5, b), task(5, 5, b), task(4, 5, b)
        add(sid, sub, "Theory", "Mid-1", 3, m1, 30)
        add(sid, sub, "Theory", "Mid-2", 6, m2, 30)
        add(sid, sub, "Theory", "Assignment-1", 2, a1[0], 5, a1[1])
        add(sid, sub, "Theory", "Assignment-2", 5, a2[0], 5, a2[1])
        add(sid, sub, "Theory", "Presentation", 4, pr[0], 5, pr[1])
        internal = (m1 + m2) / 2 + (a1[0] + a2[0]) / 2 + pr[0]
        add(sid, sub, "Theory", "End-Semester", 7,
            score(7, 60, b - .04) if internal >= 14 else "", 60)

    for sub in LABS:
        b = random.gauss(.06, .05)
        pbl, st = task(4, 10, b)
        internal = pbl + score(6, 30, b)   # PBL is already inside the 40
        add(sid, sub, "Lab", "PBL", 4, pbl, 10, st)
        add(sid, sub, "Lab", "Lab-Internal", 6, internal, 40)
        add(sid, sub, "Lab", "Lab-External", 7,
            score(7, 60, b - .03) if internal >= 14 else "", 60)

    # engagement: independent of academic ability
    for cat, titles in ACTS.items():
        interest = random.choices([0, 1, 2, 3, 4, 6], [35, 22, 18, 12, 8, 5])[0]
        talent = random.uniform(.05, .7)
        for _ in range(interest):
            won = random.random() < talent
            eng.append([sid, SEM, random.randint(1, 7), random.choice(titles), cat,
                        "Won" if won else "Participated", 2 if won else 1])

eng.sort(key=lambda r: (r[0], r[2]))
eng = [[f"ACT{n:04d}"] + r for n, r in enumerate(eng, 1)]

def write(name, header, rows):
    with open(name, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header.split(",")); w.writerows(rows)
write("attendance.csv", "student_id,semester_id,fortnight,scheduled_hours,attended_hours,attendance_percentage", att)
write("assessments.csv", "record_id,student_id,semester_id,subject_id,subject_type,assessment_type,fortnight,marks_obtained,maximum_marks,percentage,submission_status", ass)
write("engagement.csv", "activity_id,student_id,semester_id,fortnight,activity_title,category,outcome,engagement_points", eng)
