import QtQuick

// One .md file, saved half a second after the last key.
Flickable {
    id: view
    property string name
    property color ink: "#e8e8ea"
    property color accent: "#f39c12"
    property int size: 15
    property alias editor: edit
    property bool loading: false
    clip: true
    contentHeight: edit.implicitHeight
    boundsBehavior: Flickable.StopAtBounds
    function load() { loading = true; edit.text = notes.read(name); loading = false }
    function store() { if (saver.running) { saver.stop(); notes.save(saver.forName, edit.text) } }
    onNameChanged: { store(); load() }
    Component.onDestruction: store()
    TextEdit {
        id: edit
        width: view.width; height: Math.max(implicitHeight, view.height)
        color: view.ink; font.pixelSize: view.size; wrapMode: TextEdit.Wrap
        selectByMouse: true; selectionColor: Qt.alpha(view.accent, 0.4); selectedTextColor: view.ink
        textFormat: TextEdit.PlainText
        Component.onCompleted: notes.style(textDocument, view.ink.toString(), view.accent.toString(), view.size)
        onTextChanged: if (!view.loading) { saver.forName = view.name; saver.restart() }
        onCursorRectangleChanged: {
            const r = cursorRectangle
            if (r.y < view.contentY) view.contentY = r.y
            else if (r.y + r.height > view.contentY + view.height) view.contentY = r.y + r.height - view.height
        }
    }
    Timer { id: saver; property string forName; interval: 500; onTriggered: notes.save(forName, edit.text) }
    Connections { target: notes; function onEdited() { if (!saver.running && !edit.activeFocus) view.load() } }
}
