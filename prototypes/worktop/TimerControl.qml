import QtQuick

// Idle: a length to change and Start. Going: the time left and Stop.
Row {
    id: control
    required property var store
    property color ink: "#e8e8ea"
    property color quiet: "#a4a4ab"
    property color accent: "#f39c12"
    spacing: 10
    component Press: Text {
        signal hit
        color: control.accent; font.pixelSize: 15; font.weight: Font.DemiBold
        height: 32; verticalAlignment: Text.AlignVCenter
        opacity: over.hovered ? 0.75 : 1
        HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: parent.hit() }
    }
    Press { visible: !control.store.timerShown; text: "Start timer"; onHit: { length.focus = false; control.store.start(parseInt(length.text) || 25) } }
    Rectangle {
        visible: !control.store.timerShown
        width: 44; height: 32; radius: 6; color: "transparent"
        border.color: length.activeFocus ? control.accent : Qt.alpha(control.ink, 0.3)
        TextInput {
            id: length
            anchors.fill: parent
            text: control.store.minutes; color: control.ink; font.pixelSize: 15; selectByMouse: true
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            validator: IntValidator { bottom: 1; top: 180 }
            onAccepted: control.store.start(parseInt(text))
        }
        WheelHandler { onWheel: e => control.store.minutes = Math.max(5, Math.min(180, control.store.minutes + (e.angleDelta.y > 0 ? 5 : -5))) }
    }
    Text { visible: !control.store.timerShown; text: "min"; color: control.quiet; font.pixelSize: 15; height: 32; verticalAlignment: Text.AlignVCenter }
    Text { visible: control.store.timerShown; text: control.store.clock; color: control.ink; font.pixelSize: 20; font.weight: Font.DemiBold; font.features: { "tnum": 1 } height: 32; verticalAlignment: Text.AlignVCenter }
    Press { visible: control.store.timerShown; text: control.store.over ? "Clear" : "Stop"; onHit: control.store.stop() }
}
