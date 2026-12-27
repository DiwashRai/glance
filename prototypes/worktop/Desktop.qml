import QtQuick

// A pretend desktop with an editor and a taskbar, so each design is seen in its place.
Window {
    id: window
    width: 1440; height: 900; visible: true; title: "Glance worktop designs"; color: "#10141a"
    property int design: 0
    property bool open: true
    property bool timing: false  // for the pictures
    onTimingChanged: { if (timing) { store.start(25); store.end -= 7.3 * 60000 } else store.stop() }
    readonly property var designs: ["Shelf", "Sheet", "Desk", "Palette"]
    Store { id: store }
    Shortcut { sequences: ["Ctrl+Space"]; context: Qt.ApplicationShortcut; onActivated: window.open = !window.open }
    Shortcut { sequence: "Esc"; onActivated: window.open = false }
    Repeater { model: 4; Item { required property int index; Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: { window.design = index; window.open = true } } } }

    Rectangle {
        id: desktop
        width: parent.width; height: parent.height - bar.height
        gradient: Gradient { GradientStop { position: 0; color: "#355c7d" } GradientStop { position: 1; color: "#6c5b7b" } }
        Rectangle {
            x: 60; y: 44; width: parent.width - 120; height: parent.height - 84; radius: 8; color: "#1e222a"
            Rectangle { width: parent.width; height: 36; radius: 8; color: "#282d37"; Text { anchors.centerIn: parent; text: "session.py"; color: "#a9b2c0"; font.pixelSize: 13 } }
            Column {
                x: 40; y: 60; spacing: 12
                Repeater {
                    model: [[0, 210, "#c678dd"], [1, 380, "#61afef"], [1, 300, "#98c379"], [2, 420, "#abb2bf"], [2, 260, "#e5c07b"], [1, 180, "#c678dd"], [0, 0, "#000000"], [0, 250, "#c678dd"], [1, 460, "#abb2bf"], [1, 340, "#61afef"], [2, 280, "#98c379"], [2, 520, "#abb2bf"], [3, 210, "#e5c07b"], [1, 150, "#c678dd"], [0, 0, "#000000"], [0, 300, "#c678dd"], [1, 420, "#61afef"], [1, 230, "#abb2bf"], [2, 360, "#98c379"], [2, 300, "#abb2bf"], [1, 190, "#c678dd"], [0, 0, "#000000"], [0, 270, "#c678dd"], [1, 400, "#abb2bf"], [1, 310, "#61afef"], [2, 350, "#98c379"]]
                    Item { required property var modelData; width: 800; height: 12; Rectangle { x: parent.modelData[0] * 36; width: parent.modelData[1]; height: 10; radius: 5; color: parent.modelData[2]; opacity: 0.55 } }
                }
            }
        }
    }
    Item {
        anchors.fill: desktop; clip: true
        Loader {
            id: loader
            anchors.fill: parent
            function show() { setSource(window.designs[window.design] + ".qml", { store: store, open: window.open, backdrop: desktop }) }
            Component.onCompleted: show()
            Connections { target: window; function onDesignChanged() { loader.show() } }
            Binding { target: loader.item; property: "open"; value: window.open; when: loader.status === Loader.Ready }
        }
    }
    Rectangle {
        id: bar
        anchors.bottom: parent.bottom; width: parent.width; height: 50; color: "#202227"
        Row {
            x: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 18
            Repeater {
                model: ["1 Shelf", "2 Side sheet", "3 Desk", "4 One line"]
                Text {
                    required property string modelData
                    required property int index
                    text: modelData; font.pixelSize: 14; color: index === window.design ? "white" : "#a4a4ab"; font.underline: index === window.design
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { window.design = index; window.open = true } }
                }
            }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; spacing: 18
            Text { visible: store.timerShown; text: store.clock; color: "#ffb648"; font.pixelSize: 15; font.weight: Font.Bold; font.features: { "tnum": 1 } }
            Text { visible: store.active !== ""; text: store.active; color: "white"; font.pixelSize: 15; TapHandler { onTapped: window.open = !window.open } HoverHandler { cursorShape: Qt.PointingHandCursor } }
            Repeater {
                model: [["mail", "4"], ["reviews", "3"], ["tickets", "2"]]
                Text { required property var modelData; text: modelData[0] + " " + modelData[1]; color: "#a4a4ab"; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
            }
            Text { text: "10:42"; color: "#d5d5da"; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
        }
    }
}
