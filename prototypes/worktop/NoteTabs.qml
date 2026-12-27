import QtQuick

Row {
    id: tabs
    property string current: "scratch"
    property color ink: "#e8e8ea"
    property color quiet: "#a4a4ab"
    property color accent: "#f39c12"
    spacing: 20
    Repeater {
        model: notes.names
        Text {
            required property string modelData
            readonly property bool on: modelData === tabs.current
            text: modelData; color: on ? tabs.ink : tabs.quiet
            font.pixelSize: 14; font.weight: on ? Font.DemiBold : Font.Normal
            height: 30; verticalAlignment: Text.AlignVCenter
            Rectangle { width: parent.width; height: 2; y: 28; color: tabs.accent; visible: parent.on }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: tabs.current = parent.modelData }
        }
    }
}
