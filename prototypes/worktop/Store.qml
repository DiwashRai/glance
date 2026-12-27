import QtQuick

// The made-up tasks and goals, and the timer.
Item {
    id: store
    readonly property int today: 2
    property var days: [
        { name: "Mon", date: 4, goals: [{ text: "Spec 11345 agreed", done: true }] },
        { name: "Tue", date: 5, goals: [] },
        { name: "Wed", date: 6, goals: [{ text: "Spec 11402 out for review", done: false }] },
        { name: "Thu", date: 7, goals: [] },
        { name: "Fri", date: 8, goals: [{ text: "Demo 11345", done: false }, { text: "Login rework merged", done: false }] }
    ]
    property var tasks: ["Create spec for 11402", "Do code review for Sam", "Merge 11290", "Reply to Tom"]
    property string active: "Create spec for 11402"
    readonly property var others: tasks.filter(t => t !== active)

    property int minutes: 25
    property bool running: false
    property bool over: false
    property int remaining: 0
    property double end: 0
    readonly property bool timerShown: running || over
    readonly property string clock: over ? "Time's up" : Math.floor(remaining / 60) + ":" + String(remaining % 60).padStart(2, "0")

    function start(length) {
        if (length) minutes = Math.max(1, Math.min(180, length))
        end = Date.now() + minutes * 60000; remaining = minutes * 60; over = false; running = true
    }
    function stop() { running = false; over = false }
    function finish(title) {
        tasks = tasks.filter(t => t !== title)
        if (active === title) active = ""
    }
    function tick(day, goal) {
        const next = JSON.parse(JSON.stringify(days))
        next[day].goals[goal].done = !next[day].goals[goal].done
        days = next
    }
    Timer {
        interval: 200; repeat: true; running: store.running
        onTriggered: {
            store.remaining = Math.max(0, Math.ceil((store.end - Date.now()) / 1000))
            if (store.remaining === 0) { store.running = false; store.over = true }
        }
    }
}
