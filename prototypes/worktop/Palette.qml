import QtQuick
import QtQuick.Effects

// 4. One line. Type to find a note or a task, set a timer, or jot something down.
Item {
    id: root
    required property var store
    required property bool open
    property Item backdrop
    property int at: 0
    readonly property string typed: input.text.trim()
    readonly property var found: {
        const all = [...(store.active ? [{ kind: "Active", text: store.active }] : []), ...notes.names.map(n => ({ kind: "Note", text: n })), ...store.others.map(t => ({ kind: "Task", text: t }))]
        const time = typed.match(/^(?:timer\s*)?(\d{1,3})$/)
        const hits = all.filter(i => i.text.toLowerCase().includes(typed.toLowerCase()))
        if (time) return [{ kind: "Timer", text: "Start " + time[1] + " minutes", length: parseInt(time[1]) }, ...hits]
        return typed ? [...hits, { kind: "Jot", text: "Add “" + typed + "” to scratch" }] : all
    }
    readonly property var pick: found[Math.min(at, found.length - 1)]
    readonly property string noteShown: pick && pick.kind === "Note" ? pick.text : "scratch"
    function run() {
        if (!pick) return
        if (pick.kind === "Timer") store.start(pick.length)
        else if (pick.kind === "Task") store.active = pick.text
        else if (pick.kind === "Jot") notes.jot(typed)
        else if (pick.kind === "Note") { note.editor.forceActiveFocus(); return }
        input.text = ""; at = 0
    }
    onOpenChanged: if (open) input.forceActiveFocus()
    Component.onCompleted: input.forceActiveFocus()
    Rectangle { anchors.fill: parent; color: "black"; opacity: root.open ? 0.45 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
    Rectangle {
        width: 980; height: 600; radius: 18; color: "#f7f8fa"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 110
        opacity: root.open ? 1 : 0; scale: root.open ? 1 : 0.97; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
        Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        layer.enabled: true
        layer.effect: MultiEffect { shadowEnabled: true; shadowColor: "#b0000000"; shadowBlur: 1; shadowVerticalOffset: 20 }
        TextInput {
            id: input
            x: 32; y: 24; width: parent.width - 64; height: 44; font.pixelSize: 27; color: "#14161a"; verticalAlignment: Text.AlignVCenter
            selectByMouse: true; onTextEdited: root.at = 0; onAccepted: root.run()
            Keys.onDownPressed: root.at = Math.min(root.at + 1, root.found.length - 1)
            Keys.onUpPressed: root.at = Math.max(root.at - 1, 0)
            Text { visible: !input.text; anchors.verticalCenter: parent.verticalCenter; text: "Find, jot, or type 25 for a timer"; color: "#6a707b"; font.pixelSize: 27 }
        }
        Rectangle { y: 84; width: parent.width; height: 1; color: "#dcdfe5" }
        ListView {
            x: 16; y: 98; width: 350; height: 390; clip: true; model: root.found
            delegate: Rectangle {
                id: hit
                required property int index
                required property var modelData
                width: 350; height: 40; radius: 8; color: index === root.at ? "#2457d6" : "transparent"
                Text { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 252; elide: Text.ElideRight; text: hit.modelData.text; font.pixelSize: 15; color: hit.index === root.at ? "white" : "#14161a"; font.weight: hit.modelData.kind === "Active" ? Font.Bold : Font.Normal }
                Text { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: hit.modelData.kind; font.pixelSize: 13; color: hit.index === root.at ? "#dfe7ff" : "#6a707b" }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: { root.at = hit.index; root.run() } }
            }
        }
        Rectangle { x: 382; y: 85; width: 1; height: 414; color: "#dcdfe5" }
        NoteEditor { id: note; x: 412; y: 108; width: 536; height: 378; name: root.noteShown; ink: "#14161a"; accent: "#2457d6" }
        Rectangle { y: 499; width: parent.width; height: 1; color: "#dcdfe5" }
        Row {
            x: 32; y: 512
            Repeater {
                model: 5
                Column {
                    id: cell
                    required property int index
                    readonly property bool isToday: index === root.store.today
                    width: 916 / 5; spacing: 3
                    Text { text: root.store.days[cell.index].name + " " + root.store.days[cell.index].date; font.pixelSize: 13; font.weight: cell.isToday ? Font.Bold : Font.Normal; color: cell.isToday ? "#2457d6" : "#6a707b"; bottomPadding: 2 }
                    Repeater { model: root.store.days[cell.index].goals.length; Goal { required property int index; store: root.store; day: cell.index; place: index; width: 170; font.pixelSize: 14; ink: "#14161a"; quiet: "#6a707b" } }
                }
            }
        }
    }
}
