import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

ApplicationWindow {
    id: window
    required property var backend
    readonly property bool usable: backend.status === "ready" || backend.status === "saving"
    // pages this mouse supports
    readonly property var pages: ["keys", ...(backend.hasLight ? ["light"] : []),
                                  ...(backend.hasDpi ? ["dpi"] : [])]
    property string page: "keys"
    property bool closeOnceSaved: false

    width: 1240
    height: 800
    minimumWidth: 960
    minimumHeight: 600
    visible: true
    title: "Mouse Programmer"
    color: Theme.stageBottom

    onActiveChanged: active ? backend.refreshLayout() : backend.stopRecording()
    onPagesChanged: if (!pages.includes(page)) page = "keys"
    onPageChanged: backend.stopRecording()
    onClosing: close => {
        if (backend.changeCount === 0) return
        close.accepted = false
        if (backend.status === "saving") closeOnceSaved = true
        else leaving.open()
    }

    Connections {
        target: window.backend
        function onMessage(text, isError) {
            toast.show(text, isError)
            if (isError) window.closeOnceSaved = false
        }
        function onSaved() { if (window.closeOnceSaved) window.close() }
    }
    Timer {  // the layout can be switched while the window has the focus
        interval: 1000
        repeat: true
        running: window.active
        onTriggered: window.backend.watchLayout()
    }

    Stage {
        id: stage
        anchors { left: parent.left; right: panel.left; top: parent.top; bottom: parent.bottom }
        backend: window.backend
        usable: window.usable
        animate: window.active
        selected: window.usable && window.page === "keys" ? window.backend.button : -1
        onKeyChosen: index => {
            window.page = "keys"
            window.backend.selectButton(index)
        }

        RowLayout {
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 24
                      topMargin: 18 }
            ColumnLayout {
                spacing: 1
                Text {
                    Layout.fillWidth: true
                    text: window.backend.mouseName || "Mouse Programmer"
                    color: Theme.stageText
                    font { pixelSize: 21; weight: Font.DemiBold }
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    visible: window.usable && window.backend.profileCount > 1
                    text: window.backend.profile === window.backend.activeProfile
                          ? "Profile " + (window.backend.profile + 1) + ", in use"
                          : "Profile " + (window.backend.profile + 1) + ", while the mouse uses profile "
                            + (window.backend.activeProfile + 1)
                    color: Theme.stageDim
                    font.pixelSize: 13
                    elide: Text.ElideRight
                }
            }
            ProfilePicker {
                visible: window.usable && window.backend.profileCount > 1
                enabled: window.backend.status === "ready"
                backend: window.backend
            }
        }
        Text {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 24
                      bottomMargin: 18 }
            visible: window.usable
            text: window.backend.untested
                  ? "This model has not been tested. It looks compatible, and your settings are backed "
                    + "up before every change, but keep a second mouse at hand."
                  : "Click any button on the mouse to change it. " + window.backend.layoutNote
            color: window.backend.untested ? Theme.changed : Theme.stageDim
            font.pixelSize: 12
            wrapMode: Text.Wrap
        }
    }

    Rectangle {
        id: panel
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 412
        color: Theme.panel

        Notice {
            visible: !window.usable
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                      margins: 36 }
            title: ({none: "Connect your mouse", locked: "Allow access to your mouse",
                     loading: "Reading your mouse…", failed: "Could not read the mouse"
                    })[window.backend.status] ?? ""
            text: ({none: "Plug in a supported 12-button mouse and it shows up here.",
                    locked: window.backend.mouseName + " is connected, but Linux only lets the "
                            + "administrator change its settings. Allow it once and you are set.",
                    failed: window.backend.error})[window.backend.status] ?? ""
            action: ({locked: "Allow access…", failed: "Try again"})[window.backend.status] ?? ""
            detail: window.backend.status === "locked"
                    ? "Asks for your password and adds /etc/udev/rules.d/70-mouse-programmer.rules" : ""
            onTriggered: window.backend.status === "locked" ? window.backend.unlock()
                                                            : window.backend.reload()
        }

        ColumnLayout {
            visible: window.usable
            enabled: window.backend.status === "ready"
            anchors.fill: parent
            spacing: 0

            RowLayout {
                Layout.margins: 20
                Layout.bottomMargin: 12
                spacing: 8
                Segments {
                    Layout.fillWidth: true
                    visible: window.pages.length > 1
                    labels: window.pages.map(p => ({keys: "Buttons", light: "Light", dpi: "DPI"})[p])
                    glyphs: window.pages.map(p => ({keys: "keys", light: "light", dpi: "pointer"})[p])
                    current: window.pages.indexOf(window.page)
                    onChosen: index => window.page = window.pages[index]
                }
                Item { Layout.fillWidth: true; visible: window.pages.length === 1 }
                Btn {
                    id: more
                    glyph: "more"
                    Accessible.name: "More"
                    onClicked: menu.open()
                    PanelMenu {
                        id: menu
                        x: more.width - width
                        y: more.height + 4
                        Action { text: "Read mouse again"; onTriggered: window.backend.reload() }
                        Action {
                            text: "Restore a backup…"
                            enabled: window.backend.backups.length > 0
                            onTriggered: backups.open()
                        }
                        Action {
                            text: "Reset " + (window.backend.buttons[window.backend.button]?.name ?? "button")
                                  + " to factory default"
                            enabled: window.backend.canReset
                            onTriggered: window.backend.resetButton()
                        }
                    }
                }
            }

            ScrollView {
                id: scroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                contentHeight: pageHolder.height + 24
                Item {
                    id: pageHolder
                    width: scroll.availableWidth
                    height: childrenRect.height
                    KeyPage {
                        x: 20; y: 4; width: parent.width - 40
                        visible: window.page === "keys"
                        height: visible ? implicitHeight : 0
                        backend: window.backend
                    }
                    LightPage {
                        x: 20; y: 4; width: parent.width - 40
                        visible: window.page === "light"
                        height: visible ? implicitHeight : 0
                        backend: window.backend
                    }
                    DpiPage {
                        x: 20; y: 4; width: parent.width - 40
                        visible: window.page === "dpi"
                        height: visible ? implicitHeight : 0
                        backend: window.backend
                    }
                }
            }

            // appears once there is something to save
            Rectangle {
                id: saveBar
                readonly property int count: window.backend.changeCount
                readonly property bool wanted: count > 0 || window.backend.status === "saving"
                Layout.fillWidth: true
                implicitHeight: wanted ? 70 : 0
                clip: true
                color: Theme.card
                Behavior on implicitHeight { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
                Rectangle { width: parent.width; height: 1; color: Theme.line }
                RowLayout {
                    anchors { left: parent.left; right: parent.right; margins: 20 }
                    y: 16
                    spacing: 8
                    Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: Theme.changed }
                    Text {
                        Layout.fillWidth: true
                        text: window.backend.status === "saving" ? "Saving…"
                            : saveBar.count === 1 ? "1 change" : saveBar.count + " changes"
                        color: Theme.text
                        font.pixelSize: 14
                    }
                    Btn { text: "Discard"; onClicked: window.backend.discard() }
                    Btn { primary: true; text: "Save to mouse"; onClicked: window.backend.save() }
                }
            }
        }
    }

    Sheet {
        id: backups
        title: "Restore a backup"
        text: "Puts the buttons, light and DPI of all profiles back to how they were before the "
              + "change made at that time."

        // Not in the click handler: closing the sheet destroys the button that was clicked.
        function restore(index) {
            close()
            window.backend.restoreBackup(index)
        }
        Repeater {
            model: backups.opened ? window.backend.backups : []
            Btn {
                required property string modelData
                required property int index
                Layout.fillWidth: true
                text: modelData
                onClicked: backups.restore(index)
            }
        }
    }

    Sheet {
        id: leaving
        readonly property int count: window.backend.changeCount
        title: "Save your changes?"
        text: (count === 1 ? "1 change is" : count + " changes are") + " not on the mouse yet."
              + (window.backend.status === "ready" ? ""
                 : " The mouse is not connected right now, so saving has to wait.")
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Btn { text: "Cancel"; onClicked: leaving.close() }
            Item { Layout.fillWidth: true }
            Btn {
                text: "Discard"
                onClicked: {
                    leaving.close()
                    window.backend.discard()
                    window.close()
                }
            }
            Btn {
                primary: true
                text: "Save"
                enabled: window.backend.status === "ready"
                onClicked: {
                    leaving.close()
                    window.closeOnceSaved = true
                    window.backend.save()
                }
            }
        }
    }

    Rectangle {
        id: toast
        function show(text, isError) {
            message.text = text
            message.color = isError ? Theme.error : Theme.stageText
            opacity = 1
            timer.interval = isError ? 9000 : 3000
            timer.restart()
        }
        anchors { horizontalCenter: stage.horizontalCenter; bottom: stage.bottom; bottomMargin: 48 }
        width: message.width + 40
        height: message.height + 24
        radius: 12
        color: "#31373c"
        border.color: "#4b545a"
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
        Text {
            id: message
            anchors.centerIn: parent
            width: Math.min(implicitWidth, stage.width - 100)
            font.pixelSize: 14
            wrapMode: Text.Wrap
        }
        Timer { id: timer; onTriggered: toast.opacity = 0 }
        TapHandler { onTapped: toast.opacity = 0 }
    }
}
