import QtQuick

// One goal, ticked by a click.
Text {
    id: goal
    required property var store
    required property int day
    required property int place
    readonly property var it: store.days[day].goals[place]
    property color ink: "#e8e8ea"
    property color quiet: "#a4a4ab"
    text: it ? it.text : ""
    color: it && it.done ? quiet : ink
    font.pixelSize: 15; font.strikeout: !!it && it.done; elide: Text.ElideRight
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: goal.store.tick(goal.day, goal.place) }
}
