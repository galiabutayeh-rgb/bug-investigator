# Bug Investigator — אבן דרך 2: הסוכן כגרף LangGraph

**מגישים:** Ghali Abu Tayeh, Basel Awwad · קורס AI Agents, סמסטר א' תשפ"ז

## 1. הגרף

הקוד נמצא ב־`src/graph.py`. זה אותו סוכן מאבן דרך 1, אבל עכשיו הוא בנוי כגרף: 8 צמתים, לכל אחד תפקיד אחד, וקשתות מותנות שקובעות לאן ממשיכים.

```mermaid
graph TD
    start_node(["START"]) --> decide
    decide -->|"tool"| run_tool
    decide -->|"clarify"| ask_user
    decide -->|"final"| check_report
    decide -->|"refuse"| refuse
    decide -->|"unknown action"| stop
    run_tool -->|"budget left"| decide
    run_tool -->|"tool still failing or budget used up"| stop
    ask_user -->|"interrupt: the user answers"| decide
    check_report -->|"evidence verified"| ask_approval
    check_report -->|"evidence rejected, budget left"| decide
    check_report -->|"budget used up"| stop
    ask_approval -->|"interrupt: approved"| save
    ask_approval -->|"not approved"| end_node(["END"])
    save --> end_node
    refuse --> end_node
    stop --> end_node
```

| צומת | התפקיד |
|---|---|
| `decide` | רכיב ההחלטה (המודל המדומה או Gemini) מציע את הפעולה הבאה, ולא מריץ שום דבר בעצמו |
| `run_tool` | מריץ את הכלי דרך `run_tool` מאבן דרך 1 (בדיקה ב־`check()`, timeout וניסיונות חוזרים) ושומר רק ראיות חדשות |
| `ask_user` | עוצר עם `interrupt` ושואל שאלת הבהרה. כשמגיעה תשובה (`Command(resume=...)`), ממשיך מאותה נקודה |
| `check_report` | בודק שכל מזהה ראיה בדוח באמת הוחזר מכלי. אם לא, הדוח נדחה והגרף חוזר ל־`decide` |
| `ask_approval` | עוצר עם `interrupt` ושואל את המשתמש אם לשמור את הדוח כקריאה |
| `save` | מריץ את `save_report`, רק כשהאישור שמור במצב |
| `refuse`, `stop` | רושמים איך הריצה הסתיימה: סירוב או עצירה מבוקרת |

**המצב.** `GraphState` מוגדר כ־`TypedDict`. לשני שדות יש reducer (`operator.add`): `messages` ו־`evidence_ids`. השדות האלה מצטברים: כל צומת מחזיר רק את ההודעות והראיות החדשות שלו, ו־LangGraph מוסיף אותן לרשימה במקום לדרוס אותה. כל שאר השדות מתחלפים בערך החדש.

**Checkpointer.** הגרף מקומפל עם `InMemorySaver`, והמצב נשמר אחרי כל צומת לפי `thread_id`. בזכות זה הגרף יכול לעצור ב־`interrupt` ולהמשיך בדיוק מאותה נקודה, ושתי חקירות שרצות על שני threads שונים לא מתערבבות (הבדיקה `test_two_threads_do_not_mix`).
