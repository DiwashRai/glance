import QtQuick

// Today's other tasks: a click makes one the active task.
Column {
    id: list
    required property var store
    property color quiet: "#a4a4ab"
    property color ink: "#e8e8ea"
    Repeater {
        model: list.store.others
        Text {
            required property string modelData
            width: list.width; height: 30; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
            text: modelData; font.pixelSize: 15; color: hover.hovered ? list.ink : list.quiet
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: list.store.active = parent.modelData }
        }
    }
}
