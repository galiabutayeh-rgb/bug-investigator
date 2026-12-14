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

## 2. ארבעת המסלולים: בדיקות ועקבות

כל מסלול נבדק אוטומטית ב־`tests/test_graph.py` (7 בדיקות חדשות; ביחד עם הבדיקות מאבן דרך 1 עוברות 53 בדיקות בפקודה `pytest`). לכל מסלול יש גם קובץ עקבות ב־`docs/traces`, שנוצר בעזרת `graph.stream` (רשומה אחת לכל צומת שרץ). יוצרים את הקבצים מחדש עם `python make_graph_traces.py`.

| מסלול | מקרה | מה קורה | בדיקה | קובץ עקבות |
|---|---|---|---|---|
| הצלחה | C01 | שתי קריאות לכלים, דוח עם ראיות מאומתות, **עצירה לפני השמירה**. הקריאה נשמרת רק אחרי שהמשתמש אישר. אם הוא לא אישר, לא נשמר כלום | `test_success_waits_for_approval_then_saves`, `test_no_approval_means_no_ticket` | `graph_success.json` |
| חסר מידע | C04 ("It doesn't work.") | הגרף עוצר עם שאלת הבהרה **בלי להריץ אף כלי**. אחרי התשובה (`Command(resume=...)`) הוא ממשיך מאותה נקודה ומגיע לממצא | `test_missing_info_asks_then_continues` | `graph_missing_info.json` |
| כשל זמני | C01 עם שירות היסטוריה שנכשל | `run_tool` מנסה שוב והחקירה מצליחה (`attempts: 3` בעקבות). אם הכלי לא מתאושש (C05), הגרף עוצר עצירה מבוקרת ולא קורס | `test_temporary_failure_is_retried_and_recovers`, `test_failure_that_never_clears_stops_the_run` | `graph_transient_failure.json` |
| תקציב נגמר | רכיב החלטה מדומה שלא מפסיק לבקש כלים | הקשת המותנית בודקת את התקציב אחרי כל כלי. אחרי 10 החלטות הגרף עובר ל־`stop` עם `controlled_stop` | `test_endless_decider_is_stopped_by_budget` | `graph_budget.json` |

**Checkpointer.** הבדיקה `test_two_threads_do_not_mix` מריצה שתי חקירות על שני `thread_id` שונים. כל אחת עוצרת בנקודה שלה (`ask_approval` מול `ask_user`) עם הראיות שלה בלבד.

**`recursion_limit` מול התקציב.** ל־LangGraph יש מגבלה משלו על מספר הצעדים בגרף. קבענו אותה ל־100, כדי שתהיה רשת ביטחון בלבד. התקציב שלנו (10 החלטות, 12 הפעלות כלים) עוצר תמיד קודם, ובצורה מבוקרת, עם תוצאה ברורה ולא עם שגיאה.

## 3. השוואה: הגרף מול הלולאה מאבן דרך 1

**מה נשאר זהה.** הכלים, `run_tool` ו־`check()`, רכיבי ההחלטה (המודל המדומה ו־Gemini), מספרי התקציב וכלל הראיות לא השתנו. הגרף **קורא** להם. רכיבי ההחלטה לא שוכתבו: הפונקציה `as_agent_state` מתרגמת את מצב הגרף ל־`AgentState` לפני כל החלטה. כל 46 הבדיקות מאבן דרך 1 עדיין עוברות.

**מה השתנה.** באבן דרך 1 כל הזרימה הייתה בתוך פונקציה אחת (`run_investigation`) עם `while True` ושורה של `if`. בגרף כל תפקיד הוא צומת נפרד, וכל החלטה "לאן עכשיו" היא קשת מותנית עם שם. אפשר לראות את כל המסלולים בתרשים בלי לקרוא את הקוד.

**מה הרווחנו.**
- **עצירה אמיתית לאדם.** באבן דרך 1 שאלת הבהרה סיימה את הריצה, וצריך היה להתחיל חקירה חדשה עם התשובה. עכשיו `interrupt` עוצר, שומר את המצב וממשיך בדיוק מאותה נקודה.
- **אישור לפני שמירה כצעד בגרף.** האישור כבר לא דגל שהקוד מדליק. זה צומת שעוצר ומחכה לתשובה של המשתמש.
- **שמירת מצב מובנית.** ה־checkpointer מחליף את `ThreadStore` שכתבנו בעצמנו ושומר את המצב אחרי כל צומת.
- **עקבות בלי קוד נוסף.** `stream` מחזיר את העדכון של כל צומת, במקום רשימת אירועים שבנינו ידנית.

**מה המחיר.** יותר מושגים: reducers, `config` עם `thread_id`, `recursion_limit` נוסף על התקציב שלנו, ו־`Command(resume=...)`. טעות ב־reducer (למשל רשימה בלי `operator.add`) לא מפילה את הקוד, אלא דורסת בשקט את ההיסטוריה. גם הדיבאג עובר דרך הספרייה ולא דרך לולאה פשוטה שאפשר לקרוא מההתחלה עד הסוף.
