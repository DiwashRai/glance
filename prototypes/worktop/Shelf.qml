import QtQuick
import QtQuick.Effects

// 1. Rises out of the taskbar. The work above it stays in view. Drag its top edge for more room.
Item {
    id: root
    required property var store
    required property bool open
    property Item backdrop
    property real tall: 372
    Rectangle {
        id: shelf
        width: parent.width; height: root.tall + 40
        y: root.open ? parent.height - root.tall : parent.height + 20
        Behavior on y { SpringAnimation { spring: 4.2; damping: 0.42; epsilon: 0.5 } }
        color: "#1c1d20"
        layer.enabled: true
        layer.effect: MultiEffect { shadowEnabled: true; shadowBlur: 1; shadowColor: "#c0000000"; shadowVerticalOffset: -6 }
        Rectangle { width: parent.width; height: 2; color: "#f39c12" }
        Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 9; width: 48; height: 4; radius: 2; color: "#55565c" }
        MouseArea {
            width: parent.width; height: 20; cursorShape: Qt.SizeVerCursor
            onPositionChanged: e => root.tall = Math.max(300, Math.min(root.height - 60, root.tall - e.y + 10))
        }
        Item {
            id: now
            x: 40; y: 36; width: 320; height: root.tall - 56
            Text {
                id: title
                width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                text: root.store.active || "Nothing active"; color: "white"; font.pixelSize: 26; font.weight: Font.DemiBold; lineHeight: 1.05
            }
            Tasks { store: root.store; anchors.top: title.bottom; anchors.topMargin: 14; width: parent.width }
            TimerControl { store: root.store; anchors.bottom: parent.bottom }
        }
        Rectangle {
            x: 392; y: 28; width: parent.width - 392 - 400; height: root.tall - 28; color: "#26272b"
            NoteTabs { id: tabs; x: 24; y: 8 }
            NoteEditor { x: 24; y: 50; width: parent.width - 48; height: parent.height - 60; name: tabs.current }
        }
        Column {
            x: parent.width - 368; y: 36; width: 330
            Repeater {
                model: 5
                Item {
                    id: row
                    required property int index
                    readonly property var day: root.store.days[index]
                    readonly property bool isToday: index === root.store.today
                    width: 330; height: Math.max(44, goals.height + 20)
                    Text { y: 10; text: row.day.name + " " + row.day.date; font.pixelSize: 15; font.weight: row.isToday ? Font.Bold : Font.Normal; color: row.isToday ? "#f39c12" : "#a4a4ab" }
                    Rectangle { visible: row.day.goals.length === 0; x: 76; y: 20; width: 16; height: 1; color: "#55565c" }
                    Column {
                        id: goals; x: 76; y: 10; spacing: 6
                        Repeater { model: row.day.goals.length; Goal { required property int index; store: root.store; day: row.index; place: index; width: 254 } }
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#303136"; visible: row.index < 4 }
                }
            }
        }
    }
}
