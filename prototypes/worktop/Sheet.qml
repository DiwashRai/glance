import QtQuick
import QtQuick.Effects

// 2. A tall sheet of frosted glass on the right edge, to work beside.
Item {
    id: root
    required property var store
    required property bool open
    property Item backdrop
    Item {
        id: sheet
        width: 500; height: parent.height
        x: root.open ? parent.width - width : parent.width + 30
        Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        ShaderEffectSource { id: behind; anchors.fill: parent; visible: false; sourceItem: root.backdrop; sourceRect: Qt.rect(sheet.x, 0, sheet.width, sheet.height) }
        MultiEffect { anchors.fill: parent; source: behind; blurEnabled: true; blur: 1; blurMax: 64; autoPaddingEnabled: false; saturation: 0.3 }
        Rectangle { anchors.fill: parent; color: "#c4141a22" }
        Rectangle { width: 1; height: parent.height; color: "#50ffffff" }

        Row {
            id: week
            x: 32; y: 28; width: parent.width - 64
            Repeater {
                model: 5
                Column {
                    id: cell
                    required property int index
                    readonly property bool isToday: index === root.store.today
                    width: week.width / 5; spacing: 8
                    Rectangle {
                        width: 52; height: 52; radius: 26; color: cell.isToday ? "#eaf2f8" : "transparent"
                        Column {
                            anchors.centerIn: parent
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: root.store.days[cell.index].name; font.pixelSize: 13; color: cell.isToday ? "#141a22" : "#b9c4ce" }
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: root.store.days[cell.index].date; font.pixelSize: 16; font.weight: Font.DemiBold; color: cell.isToday ? "#141a22" : "white" }
                        }
                    }
                    Row {
                        width: 52; height: 6; spacing: 5; leftPadding: (52 - (root.store.days[cell.index].goals.length * 11 - 5)) / 2
                        Repeater { model: root.store.days[cell.index].goals; Rectangle { required property var modelData; width: 6; height: 6; radius: 3; color: modelData.done ? "#6f7d89" : "#ffb648" } }
                    }
                }
            }
        }
        Column {
            id: ahead
            x: 32; anchors.top: week.bottom; anchors.topMargin: 18; spacing: 8
            Repeater {
                model: root.store.days.length
                Column {
                    id: dayGoals
                    required property int index
                    spacing: 8; visible: index >= root.store.today && root.store.days[index].goals.length > 0
                    Repeater {
                        model: root.store.days[dayGoals.index].goals.length
                        Row {
                            required property int index
                            spacing: 14
                            Text { width: 34; text: root.store.days[dayGoals.index].name; color: "#b9c4ce"; font.pixelSize: 15 }
                            Goal { store: root.store; day: dayGoals.index; place: parent.index; ink: "white"; quiet: "#8f9ba6"; width: 380 }
                        }
                    }
                }
            }
        }
        Rectangle {
            id: now
            x: 20; anchors.top: ahead.bottom; anchors.topMargin: 22; width: parent.width - 40; height: 112; radius: 12; color: "#22ffffff"
            Text { x: 18; y: 16; width: parent.width - 36; elide: Text.ElideRight; text: root.store.active || "Nothing active"; color: "white"; font.pixelSize: 21; font.weight: Font.DemiBold }
            TimerControl { store: root.store; x: 18; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; accent: "#ffb648"; quiet: "#b9c4ce" }
        }
        NoteTabs { id: tabs; x: 32; anchors.top: now.bottom; anchors.topMargin: 20; quiet: "#b9c4ce"; accent: "#ffb648" }
        NoteEditor { x: 32; width: parent.width - 64; anchors.top: tabs.bottom; anchors.topMargin: 14; anchors.bottom: parent.bottom; anchors.bottomMargin: 20; name: tabs.current; ink: "#f2f5f7"; accent: "#ffb648" }
    }
}
