import QtQuick
import QtQuick.Effects

// 3. A real desk: every note is a sheet of paper, to drag about and leave where it makes sense.
Item {
    id: root
    required property var store
    required property bool open
    property Item backdrop
    property int highest: 10
    opacity: open ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 160 } }
    Rectangle { anchors.fill: parent; color: "#24443f" }

    component Sheet: Item {
        id: paper
        property color colour: "#fbfbf8"
        property real tilt: 0
        property real homeX
        property real homeY
        property int from: 0
        default property alias inside: face.data
        x: homeX; y: homeY
        rotation: drag.active ? 0 : tilt
        scale: drag.active ? 1.03 : 1
        Behavior on rotation { SpringAnimation { spring: 3; damping: 0.25; epsilon: 0.05 } }
        Behavior on scale { SpringAnimation { spring: 5; damping: 0.4; epsilon: 0.002 } }
        Rectangle {
            id: face
            anchors.fill: parent; radius: 3; color: paper.colour
            layer.enabled: true; layer.smooth: true
            layer.effect: MultiEffect { shadowEnabled: true; shadowColor: "#90000000"; shadowBlur: drag.active ? 1 : 0.5; shadowVerticalOffset: drag.active ? 18 : 5 }
        }
        DragHandler { id: drag; onActiveChanged: if (active) paper.z = ++root.highest }
        TapHandler { onPressedChanged: if (pressed) paper.z = ++root.highest }
    }

    // The week, a strip of tape along the back of the desk
    Row {
        x: 60; y: 30
        Repeater {
            model: 5
            Rectangle {
                id: cell
                required property int index
                readonly property bool isToday: index === root.store.today
                width: (root.width - 120) / 5; height: 96; color: isToday ? "#fbfbf8" : "#18ffffff"
                Rectangle { width: 1; height: parent.height; color: "#40ffffff"; visible: cell.index > 0 && !cell.isToday }
                Text { x: 16; y: 12; text: root.store.days[cell.index].name + " " + root.store.days[cell.index].date; font.pixelSize: 14; font.weight: Font.DemiBold; color: cell.isToday ? "#1d2523" : "#bcd3cd" }
                Column {
                    x: 16; y: 38; spacing: 4
                    Repeater { model: root.store.days[cell.index].goals.length; Goal { required property int index; store: root.store; day: cell.index; place: index; width: cell.width - 28; ink: cell.isToday ? "#1d2523" : "white"; quiet: cell.isToday ? "#66706d" : "#a5c0b9" } }
                }
            }
        }
    }
    Repeater {
        model: notes.names
        Sheet {
            id: sheet
            required property int index
            required property string modelData
            readonly property var spots: [[400, 176, 460, 500, -0.6], [900, 190, 360, 330, 1.2], [985, 540, 350, 260, -1.4], [60, 500, 325, 300, 0.9]]
            readonly property var spot: spots[index % 4]
            homeX: spot[0] + 30 * Math.floor(index / 4); homeY: spot[1]; width: spot[2]; height: spot[3]; tilt: spot[4]; z: 4 - index
            Text { x: 22; y: 12; text: sheet.modelData + ".md"; color: "#66706d"; font.pixelSize: 13 }
            NoteEditor { x: 22; y: 40; width: sheet.width - 44; height: sheet.height - 56; name: sheet.modelData; ink: "#1d2523"; accent: "#b3470b" }
        }
    }
    Sheet {
        homeX: 90; homeY: 184; width: 270; height: 270; tilt: -2; colour: "#ffc83d"; z: 9
        Text { id: title; x: 20; y: 20; width: 230; wrapMode: Text.Wrap; text: root.store.active || "Nothing active"; font.pixelSize: 24; font.weight: Font.Bold; color: "#241a00"; lineHeight: 1.05 }
        Tasks { store: root.store; x: 20; anchors.top: title.bottom; anchors.topMargin: 10; width: 230; quiet: "#5b4600"; ink: "#000000" }
        TimerControl { store: root.store; x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; ink: "#241a00"; quiet: "#5b4600"; accent: "#8a2c00" }
    }
}
