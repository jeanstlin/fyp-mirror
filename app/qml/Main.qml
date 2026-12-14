// #FYP — QML 界面（自有年轻化设计：圆角、粉色强调、一体化标题栏）
// 后端：backend.py 的 Backend 对象（context property: backend）
import QtQuick
import QtQuick.Window
import QtQuick.Dialogs

Window {
    id: win
    width: 1400
    height: 840
    minimumWidth: 1240
    minimumHeight: 700
    visible: true
    title: "#FYP"
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint

    // ---------- palette ----------
    readonly property color brand: "#2563EB"
    readonly property color brandHover: "#2F6BD8"
    readonly property color brandPress: "#1B4FD6"
    readonly property color panel: "#FFFFFF"
    readonly property color border: "#DFE6F0"
    readonly property color inputBg: "#FFFFFF"
    readonly property color selBg: "#E1EBFC"
    readonly property color hoverBg: "#EFF4FD"
    readonly property color ink: "#1D2739"
    readonly property color sub: "#55677F"
    readonly property color faint: "#5B6B87"
    readonly property var cats: ["全部", "美剧", "综艺", "动漫"]

    // ---------- draft / dirty ----------
    // dirty = 草稿相对「载入时的快照」有改动（与原版 textChanged 置脏一致：
    // 外部更新不算脏，用户改过才算）
    property string draftTitle: ""
    property string draftEn: ""
    property string draftText: ""
    property string loadedTitle: ""
    property string loadedEn: ""
    property string loadedText: ""
    // 图标墨迹中心偏移（按字形实测：字形在字体框里位置各异，几何居中≠看着居中）
    property var glyphNudge: ({
        "⌕": [0, -0.25], "▦": [0, -0.75], "▤": [0, -0.75], "◉": [0, -0.75],
        "✎": [0.25, 0.25], "Aa": [0.25, 0], "☁": [0, -1.25],
        "⧉": [0, 0.75], "⛶": [0, -0.5]
    })
    function gn(g, i) { var v = glyphNudge[g]; return v ? v[i] : 0 }
    property bool loadingDraft: false
    property string loadedId: "__none__"
    readonly property bool dirty: backend.hasEdit &&
        (draftTitle !== loadedTitle || draftEn !== loadedEn ||
         draftText !== loadedText)
    property var pendingAction: null
    property bool settingsOpen: false

    function openSettings() {
        slideOutAnim.stop()
        settingsCard.visible = true
        win.settingsOpen = true
        slideInAnim.start()
        rootItem.forceActiveFocus()
    }
    function closeSettings() {
        slideInAnim.stop()
        slideOutAnim.to = settingsCard.width + 24
        slideOutAnim.start()
    }

    NumberAnimation {
        id: slideInAnim
        target: setSlide; property: "x"; to: 0
        duration: 260; easing.type: Easing.OutCubic
    }
    NumberAnimation {
        id: slideOutAnim
        target: setSlide; property: "x"
        duration: 230; easing.type: Easing.OutCubic
        onStopped: { settingsCard.visible = false; win.settingsOpen = false }
    }

    function loadDraft() {
        loadingDraft = true
        draftTitle = backend.editTitle
        draftEn = backend.editEn
        draftText = backend.editText
        loadedTitle = draftTitle
        loadedEn = draftEn
        loadedText = draftText
        loadedId = backend.editId
        // 字段命令式同步（不用绑定回写，避免 TextEdit 光标被重置）
        titleField.text = draftTitle
        enField.text = draftEn
        textArea.text = draftText
        loadingDraft = false
    }

    function addTagToDraft(tag) {
        if (!backend.hasEdit) return
        var t = win.draftText
        if (t.indexOf(tag) >= 0) return
        textArea.text = t.length === 0 ? tag
                        : (/\s$/.test(t) ? t + tag : t + " " + tag)
    }

    // 切换类动作统一入口：有未保存修改先确认丢弃
    function tryNavigate(fn) {
        if (dirty) {
            pendingAction = fn
            discardBox.open()
        } else {
            fn()
        }
    }

    function urlToPath(u) {
        var s = decodeURIComponent(u.toString())
        if (/^file:\/\/\/[A-Za-z]:/.test(s)) return s.slice(8)
        if (s.indexOf("file://") === 0) return s.slice(7)
        return s
    }

    Component.onCompleted: loadDraft()

    Connections {
        target: backend
        function onEditIdChanged() {
            if (backend.editId !== win.loadedId) win.loadDraft()
        }
        function onEditChanged() {
            // 云端拉取等外部更新改了编辑中的剧时，草稿没脏就跟着刷新
            if (!win.dirty && backend.editId === win.loadedId)
                win.loadDraft()
        }
        function onTokenRequired() { tokenBox.open() }
        function onAppUpdateChanged() {
            if (backend.appRestartNeeded) restartBox.open()
        }
    }

    // ================================================================
    //  reusable components
    // ================================================================
    component SaButton: Rectangle {
        id: btn
        property string text: ""
        property string glyph: ""
        property bool primary: false
        property bool danger: false
        property bool enabledBtn: true
        signal clicked()
        implicitHeight: 32
        implicitWidth: btnRow.implicitWidth + 30
        radius: 8
        color: danger ? (ma.pressed && enabledBtn ? "#96281B"
                         : ma.containsMouse && enabledBtn ? "#B03A2E"
                         : "#C0392B")
               : primary ? (ma.pressed && enabledBtn ? win.brandPress
                            : ma.containsMouse && enabledBtn ? win.brandHover
                            : win.brand)
                         : (ma.pressed && enabledBtn ? win.selBg
                            : ma.containsMouse && enabledBtn ? win.hoverBg
                            : win.panel)
        border.color: danger ? "#C0392B" : primary ? color : win.border
        border.width: primary ? 0 : 1
        opacity: enabledBtn ? 1.0 : 0.45
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Row {
            id: btnRow
            anchors.centerIn: parent
            spacing: 5
            Item {
                width: 16
                height: 16
                anchors.verticalCenter: parent.verticalCenter
                visible: btn.glyph.length > 0
                Text {
                    anchors.centerIn: parent
                    anchors.horizontalCenterOffset: win.gn(btn.glyph, 0)
                    anchors.verticalCenterOffset: win.gn(btn.glyph, 1)
                    text: btn.glyph
                    font.pixelSize: 13
                    color: (btn.primary || btn.danger) ? "#FFFFFF" : win.brand
                }
            }
            Text {
                id: btnLabel
                anchors.verticalCenter: parent.verticalCenter
                text: btn.text
                font.pixelSize: 13
                color: (btn.primary || btn.danger) ? "#FFFFFF" : win.ink
            }
        }
        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: btn.enabledBtn ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: if (btn.enabledBtn) btn.clicked()
        }
    }

    // 显示列表格子里的小按钮（编辑/删除）：26 高，状态色瞬时切换不渐变；切换剧是右上 ↔ 图标钮
    component MiniBtn: Rectangle {
        id: mbtn
        property string text: ""
        property bool primary: false
        signal clicked()
        implicitHeight: 26
        implicitWidth: mbtnLabel.implicitWidth + 20
        radius: 7
        color: primary ? (mma.pressed ? win.brandPress
                          : mma.containsMouse ? win.brandHover : win.brand)
               : (mma.pressed ? win.selBg
                  : mma.containsMouse ? win.hoverBg : "#FFFFFF")
        border.color: primary ? color : win.border
        border.width: 1
        Text {
            id: mbtnLabel
            anchors.centerIn: parent
            text: mbtn.text
            font.pixelSize: 12
            color: mbtn.primary ? "#FFFFFF" : win.ink
        }
        MouseArea {
            id: mma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: mbtn.clicked()
        }
    }

    component IconBtn: Rectangle {
        id: ibtn
        property string glyph: ""
        property color glyphColor: win.sub
        property bool enabledBtn: true
        property bool primary: false
        signal clicked()
        width: 30
        height: 30
        radius: 8
        color: primary ? (ima.pressed ? win.brandPress
                          : ima.containsMouse ? win.brandHover : win.brand)
               : (ima.pressed && enabledBtn ? win.selBg
                  : ima.containsMouse && enabledBtn ? win.hoverBg : "#FFFFFF")
        border.color: primary ? color : win.border
        border.width: 1
        opacity: enabledBtn ? 1.0 : 0.45
        Text {
            anchors.centerIn: parent
            anchors.horizontalCenterOffset: win.gn(ibtn.glyph, 0)
            anchors.verticalCenterOffset: win.gn(ibtn.glyph, 1)
            text: ibtn.glyph
            font.pixelSize: 14
            color: ibtn.primary ? "#FFFFFF" : ibtn.glyphColor
        }
        MouseArea {
            id: ima
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: ibtn.enabledBtn ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: if (ibtn.enabledBtn) ibtn.clicked()
        }
    }

    component SaField: Rectangle {
        id: fld
        property alias text: input.text
        property string placeholder: ""
        property string glyph: ""
        property int echoMode: TextInput.Normal
        signal edited()
        implicitHeight: 32
        radius: 8
        color: win.inputBg
        border.width: 1
        border.color: input.activeFocus ? win.brand : win.border
        Item {
            width: 16
            height: 16
            anchors.left: parent.left
            anchors.leftMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            visible: fld.glyph.length > 0
            Text {
                anchors.centerIn: parent
                anchors.horizontalCenterOffset: win.gn(fld.glyph, 0)
                anchors.verticalCenterOffset: win.gn(fld.glyph, 1)
                text: fld.glyph
                font.pixelSize: 13
                color: win.faint
            }
        }
        TextInput {
            id: input
            anchors.fill: parent
            anchors.leftMargin: fld.glyph.length > 0 ? 29 : 8
            anchors.rightMargin: 8
            verticalAlignment: TextInput.AlignVCenter
            font.pixelSize: 13
            color: win.ink
            clip: true
            echoMode: fld.echoMode
            selectByMouse: true
            onTextEdited: fld.edited()
        }
        Text {
            anchors.fill: parent
            anchors.leftMargin: fld.glyph.length > 0 ? 29 : 8
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 13
            color: win.faint
            text: fld.placeholder
            visible: input.text.length === 0 && !input.activeFocus
        }
    }

    component SaArea: Rectangle {
        id: area
        property alias text: edit.text
        signal edited()
        radius: 8
        color: win.inputBg
        border.width: 1
        border.color: edit.activeFocus ? win.brand : win.border
        Flickable {
            id: flick
            anchors.fill: parent
            anchors.margins: 6
            contentWidth: width
            contentHeight: edit.contentHeight
            clip: true
            TextEdit {
                id: edit
                width: flick.width
                font.pixelSize: 13
                color: win.ink
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                selectByMouse: true
                onTextChanged: if (!win.loadingDraft) area.edited()
                onCursorRectangleChanged: {
                    var r = cursorRectangle
                    if (r.y + r.height > flick.contentY + flick.height)
                        flick.contentY = r.y + r.height - flick.height
                    else if (r.y < flick.contentY)
                        flick.contentY = r.y
                }
            }
        }
    }

    // 通用确认/提示弹层
    component OverlayBox: Item {
        id: box
        property string heading: ""
        property string message: ""
        property string confirmText: "确定"
        property string cancelText: "取消"
        property bool danger: false
        property bool infoOnly: false
        signal confirmed()
        anchors.fill: parent
        visible: false
        opacity: 0
        z: 90
        function open() { visible = true; fadeIn.restart() }
        function close() { fadeOut.restart() }
        ParallelAnimation {
            id: fadeIn
            NumberAnimation { target: box; property: "opacity"; to: 1; duration: 160; easing.type: Easing.OutCubic }
            NumberAnimation { target: card; property: "scale"; from: 0.97; to: 1; duration: 180; easing.type: Easing.OutCubic }
        }
        SequentialAnimation {
            id: fadeOut
            NumberAnimation { target: box; property: "opacity"; to: 0; duration: 130; easing.type: Easing.OutCubic }
            ScriptAction { script: box.visible = false }
        }
        Rectangle { anchors.fill: parent; color: "#000000"; opacity: 0.32 }
        MouseArea { anchors.fill: parent; onClicked: if (!box.infoOnly) { box.close() } }
        Rectangle {
            id: card
            width: 380
            height: cardCol.implicitHeight + 44
            anchors.centerIn: parent
            color: "#FFFFFF"
            border.color: win.border
            border.width: 1
            MouseArea { anchors.fill: parent }
            Column {
                id: cardCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 22
                spacing: 12
                Text {
                    text: box.heading
                    font.pixelSize: 15
                    font.bold: true
                    color: win.ink
                    visible: text.length > 0
                }
                Text {
                    width: parent.width
                    text: box.message
                    font.pixelSize: 13
                    color: win.sub
                    wrapMode: Text.Wrap
                    lineHeight: 1.35
                }
                Row {
                    anchors.right: parent.right
                    spacing: 8
                    SaButton {
                        text: box.cancelText
                        visible: !box.infoOnly
                        onClicked: box.close()
                    }
                    SaButton {
                        text: box.infoOnly ? "知道了" : box.confirmText
                        primary: !box.danger
                        danger: box.danger
                        onClicked: { box.close(); box.confirmed() }
                    }
                }
            }
        }
    }

    // ================================================================
    //  layout root
    // ================================================================
    Item {
        id: rootItem
        anchors.fill: parent
        focus: true

        Rectangle {
            anchors.fill: parent
            radius: 16
            color: "#ECF0F6"
            clip: true
            Item {
                anchors.right: parent.right
                anchors.top: parent.top
                width: 420
                height: 190
                opacity: 0.35
                Repeater {
                    model: ["#F7C8DC", "#FCEABB", "#CFEBC2", "#BFD9F8", "#DDD3F8"]
                    Rectangle {
                        required property string modelData
                        required property int index
                        x: 185 + index * 42
                        y: -150
                        width: 24
                        height: 380
                        rotation: 38
                        color: modelData
                    }
                }
            }
            Item {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                width: 300
                height: 130
                opacity: 0.3
                Repeater {
                    model: ["#F7C8DC", "#FCEABB", "#CFEBC2", "#BFD9F8", "#DDD3F8"]
                    Rectangle {
                        required property string modelData
                        required property int index
                        x: -30 + index * 42
                        y: -40
                        width: 24
                        height: 300
                        rotation: 38
                        color: modelData
                    }
                }
            }
        }

        Keys.onPressed: function (e) {
            if (fullOverlay.visible) {
                if (e.key === Qt.Key_Escape) fullOverlay.close()
                return
            }
            if (e.key === Qt.Key_Left) { win.tryNavigate(function () { backend.step(-1) }); e.accepted = true }
            else if (e.key === Qt.Key_Right) { win.tryNavigate(function () { backend.step(1) }); e.accepted = true }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: rootItem.forceActiveFocus()
        }

        Column {
            anchors.fill: parent
            spacing: 0

            // ---------- title band (integrated window chrome) ----------
            Rectangle {
                id: titleBand
                width: parent.width
                height: 60
                color: "transparent"
                MouseArea {
                    anchors.fill: parent
                    onPressed: win.startSystemMove()
                }
                Row {
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    Image {
                        width: 96; height: 45
                        anchors.verticalCenter: parent.verticalCenter
                        source: backend.bandLogoUrl
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                    }
                    SaField {
                        id: searchField
                        objectName: "searchField"
                        width: 366
                        anchors.verticalCenter: parent.verticalCenter
                        placeholder: "搜索剧名、文案..."
                        glyph: "⌕"
                        onEdited: backend.setSearch(text)
                    }
                }
                Row {
                    anchors.right: parent.right
                    anchors.rightMargin: 6
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    SaButton {
                        text: backend.appDlActive
                              ? ("更新中 "
                                 + Math.round(backend.appUpdateProgress
                                              * 100) + "%")
                              : "更新程序"
                        glyph: "↑"
                        primary: true
                        enabledBtn: !backend.appDlActive
                        visible: backend.appUpdateAvailable
                                 || backend.appDlActive
                        onClicked: backend.applyAppUpdate()
                    }
                    SaButton {
                        text: "手机版"
                        onClicked: installOverlay.open()
                    }
                    SaButton {
                        text: "刷新"
                        glyph: "⟳"
                        onClicked: backend.refreshLibrary()
                    }
                    SaButton {
                        text: "导入文案库"
                        glyph: "↓"
                        onClicked: importDialog.open()
                    }
                    SaButton {
                        text: "导出文案库"
                        glyph: "↑"
                        onClicked: exportDialog.open()
                    }
                    SaButton {
                        text: "添加剧"
                        glyph: "+"
                        primary: true
                        onClicked: win.tryNavigate(function () {
                            backend.addShow()
                            focusTimer.restart()
                        })
                    }
                    Row {
                        spacing: 2
                        anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        width: 36; height: 32; radius: 6
                        color: win.settingsOpen ? win.selBg
                               : gearMa.containsMouse ? win.hoverBg
                               : "transparent"
                        Canvas {
                            anchors.centerIn: parent
                            width: 18; height: 18
                            onPaint: {
                                var ctx = getContext("2d")
                                ctx.clearRect(0, 0, 18, 18)
                                ctx.strokeStyle = "#55677F"
                                ctx.lineWidth = 1.3
                                ctx.save()
                                ctx.translate(9, 9)
                                var teeth = 8
                                var pitch = Math.PI * 2 / teeth
                                var toothHalf = pitch * 0.22
                                ctx.beginPath()
                                for (var d = 0; d <= 360; d += 2) {
                                    var t = d * Math.PI / 180
                                    var ph = t % pitch
                                    var r = (ph < toothHalf
                                             || ph > pitch - toothHalf)
                                            ? 8.4 : 5.8
                                    var x = Math.cos(t) * r
                                    var y = Math.sin(t) * r
                                    if (d === 0) ctx.moveTo(x, y)
                                    else ctx.lineTo(x, y)
                                }
                                ctx.closePath()
                                ctx.stroke()
                                ctx.beginPath()
                                ctx.arc(0, 0, 2.5, 0, Math.PI * 2)
                                ctx.stroke()
                                ctx.restore()
                            }
                        }
                        MouseArea { id: gearMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.settingsOpen ? win.closeSettings() : win.openSettings() }
                    }
                    Rectangle {
                        width: 1; height: 22
                        anchors.verticalCenter: parent.verticalCenter
                        color: win.border
                    }
                    Row {
                        spacing: 2
                        anchors.verticalCenter: parent.verticalCenter
                        Rectangle {
                            width: 36; height: 32; radius: 6
                            color: minMa.containsMouse ? win.hoverBg : "transparent"
                            Text { anchors.centerIn: parent; text: "—"; font.pixelSize: 12; color: win.sub }
                            MouseArea { id: minMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.showMinimized() }
                        }
                        Rectangle {
                            width: 36; height: 32; radius: 6
                            color: maxMa.containsMouse ? win.hoverBg : "transparent"
                            Item {
                                anchors.centerIn: parent
                                width: 12; height: 12
                                Rectangle {
                                    visible: win.visibility !== Window.Maximized
                                    anchors.centerIn: parent
                                    width: 11; height: 11
                                    color: "transparent"
                                    border.color: win.sub
                                    border.width: 1
                                }
                                Rectangle {
                                    visible: win.visibility === Window.Maximized
                                    x: 3.5; y: 0
                                    width: 8.5; height: 8.5
                                    color: "transparent"
                                    border.color: win.sub
                                    border.width: 1
                                }
                                Rectangle {
                                    visible: win.visibility === Window.Maximized
                                    x: 0; y: 3.5
                                    width: 8.5; height: 8.5
                                    color: maxMa.containsMouse ? win.hoverBg : "#ECF0F6"
                                    border.color: win.sub
                                    border.width: 1
                                }
                            }
                            MouseArea { id: maxMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.visibility === Window.Maximized ? win.showNormal() : win.showMaximized() }
                        }
                        Rectangle {
                            width: 36; height: 32; radius: 6
                            color: closeMa.containsMouse ? "#E81123" : "transparent"
                            Text { anchors.centerIn: parent; text: "✕"; font.pixelSize: 12; color: closeMa.containsMouse ? "#FFFFFF" : win.sub }
                            MouseArea { id: closeMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.close() }
                        }
                    }
                    }
                }
            }

            Item {
                width: parent.width
                height: parent.height - 60
                Column {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    anchors.topMargin: 12
                    height: parent.height - 56
                    spacing: 10


            // ---------- body ----------
            Row {
                width: parent.width
                height: parent.height
                spacing: 12

                // ===== sidebar: categories + favorites =====
                Item {
                    width: 168
                    height: parent.height
                    Column {
                        anchors.fill: parent
                        anchors.rightMargin: 10
                        anchors.bottomMargin: 44
                        spacing: 2
                        Repeater {
                            model: [
                                { name: "全部", glyph: "▦", cnt: backend.catCounts.all },
                                { name: "美剧", glyph: "▤", cnt: backend.catCounts["美剧"] },
                                { name: "综艺", glyph: "✦", cnt: backend.catCounts["综艺"] },
                                { name: "动漫", glyph: "◉", cnt: backend.catCounts["动漫"] }
                            ]
                            delegate: Rectangle {
                                required property var modelData
                                width: parent.width
                                height: 36
                                radius: 8
                                color: backend.categoryName === modelData.name ? win.selBg
                                       : navMa.containsMouse ? win.hoverBg : "transparent"
                                Row {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 10
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 8
                                    Item {
                                        width: 16
                                        height: 16
                                        anchors.verticalCenter: parent.verticalCenter
                                        Text {
                                            anchors.centerIn: parent
                                            anchors.horizontalCenterOffset: win.gn(modelData.glyph, 0)
                                            anchors.verticalCenterOffset: win.gn(modelData.glyph, 1)
                                            text: modelData.glyph
                                            font.pixelSize: 13
                                            color: backend.categoryName === modelData.name ? win.brand : win.sub
                                        }
                                    }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.name
                                        font.pixelSize: 13
                                        color: backend.categoryName === modelData.name ? win.brand : win.ink
                                    }
                                }
                                Text {
                                    anchors.right: parent.right
                                    anchors.rightMargin: 10
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.cnt
                                    font.pixelSize: 12
                                    color: win.faint
                                }
                                MouseArea {
                                    id: navMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        var name = modelData.name
                                        win.tryNavigate(function () { backend.setCategory(name) })
                                    }
                                }
                            }
                        }
                        Item { width: parent.width; height: 8 }
                        Rectangle {
                            width: parent.width
                            height: 1
                            color: win.border
                        }
                        Item { width: parent.width; height: 8 }
                        Text {
                            text: "常用"
                            font.pixelSize: 12
                            color: win.sub
                            leftPadding: 10
                        }
                        Item { width: parent.width; height: 4 }
                        Repeater {
                            model: backend.favList
                            delegate: Rectangle {
                                required property var modelData
                                width: parent.width
                                height: 34
                                radius: 8
                                color: favMa.containsMouse ? win.hoverBg : "transparent"
                                Row {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 10
                                    anchors.right: parent.right
                                    anchors.rightMargin: 26
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 6
                                    Text {
                                        id: favTitle
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.title
                                        font.pixelSize: 13
                                        color: win.ink
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth, modelData.en.length ? 62 : 122)
                                    }
                                    Text {
                                        id: favEn
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.en
                                        font.pixelSize: 11
                                        color: win.sub
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth, 122 - favTitle.width - 6)
                                        visible: modelData.en.length > 0
                                    }
                                }
                                MouseArea {
                                    id: favMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        searchField.text = ""
                                        backend.gotoShow(modelData.id)
                                    }
                                }
                                Text {
                                    anchors.right: parent.right
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "✕"
                                    font.pixelSize: 11
                                    color: win.faint
                                    visible: favMa.containsMouse
                                    MouseArea {
                                        anchors.fill: parent
                                        anchors.margins: -8
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: backend.toggleFav(modelData.id)
                                    }
                                }
                            }
                        }
                        Text {
                            text: "暂无常用"
                            font.pixelSize: 12
                            color: win.faint
                            leftPadding: 10
                            visible: backend.favList.length === 0
                        }
                    }
                    Rectangle {
                        anchors.right: parent.right
                        width: 1
                        height: parent.height
                        color: win.border
                    }
                    SaButton {
                        anchors.left: parent.left
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 4
                        width: parent.width - 10
                        text: "发布文案库"
                        glyph: "☁"
                        onClicked: win.tryNavigate(function () { backend.publish() })
                    }
                }

                // ===== list card =====
                Rectangle {
                    width: 290
                    height: parent.height
                    radius: 14
                    color: "#FFFFFF"
                    border.color: win.border
                    border.width: 1
                Column {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 6

                    Rectangle {
                        width: parent.width
                        height: parent.height - 24
                        radius: 10
                        color: "transparent"

                        ListView {
                            id: listView
                            objectName: "listView"
                            anchors.fill: parent
                            anchors.margins: 1
                            clip: true
                            model: backend.showsModel
                            currentIndex: backend.currentRow
                            interactive: false
                            boundsBehavior: Flickable.StopAtBounds
                            cacheBuffer: 8000
                            reuseItems: true
                            // interactive:false also kills native wheel scrolling,
                            // so the wheel is handled explicitly (drag stays off,
                            // wheel + the hand-drawn scrollbar still scroll).
                            WheelHandler {
                                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                                onWheel: function (event) {
                                    var d = event.angleDelta.y !== 0
                                            ? event.angleDelta.y / 120 * 132
                                            : event.pixelDelta.y
                                    var maxY = Math.max(0, listView.contentHeight - listView.height)
                                    listView.contentY = Math.max(0, Math.min(maxY, listView.contentY - d))
                                    event.accepted = true
                                }
                            }

                            add: Transition {
                                NumberAnimation { properties: "opacity"; from: 0; to: 1; duration: 150; easing.type: Easing.OutCubic }
                            }
                            remove: Transition {
                                NumberAnimation { properties: "opacity"; from: 1; to: 0; duration: 130; easing.type: Easing.OutCubic }
                            }
                            displaced: Transition {
                                NumberAnimation { properties: "y"; duration: 160; easing.type: Easing.OutCubic }
                            }

                            delegate: Rectangle {
                                id: rowItem
                                required property string sid
                                required property string title
                                required property string en
                                required property bool checked
                                width: ListView.view.width
                                height: 44
                                color: "transparent"
                                readonly property bool isCurrent: sid === backend.currentId
                                Rectangle {
                                    anchors.fill: parent
                                    anchors.leftMargin: 6
                                    anchors.rightMargin: 14
                                    anchors.topMargin: 2
                                    anchors.bottomMargin: 2
                                    radius: 8
                                    color: rowItem.isCurrent ? win.selBg
                                           : ((rowMa.containsMouse || arrowMa.containsMouse) && !listView.moving && !listView.flicking) ? win.hoverBg
                                           : "transparent"
                                }
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 6
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 3
                                    height: 20
                                    radius: 1.5
                                    color: win.brand
                                    visible: rowItem.isCurrent
                                }
                                Row {
                                    anchors.left: parent.left
                                    anchors.leftMargin: 15
                                    anchors.right: parent.right
                                    anchors.rightMargin: 14
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 6
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: title
                                        font.pixelSize: 13
                                        color: win.ink
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth, rowItem.width - 29 - (en.length ? rowEn.width + 6 : 0))
                                    }
                                    Text {
                                        id: rowEn
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: en
                                        font.pixelSize: 11
                                        color: win.sub
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth, (rowItem.width - 29) * 0.45)
                                        visible: en.length > 0
                                    }
                                }
                                MouseArea {
                                    id: rowMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: function (mouse) {
                                        var id = sid
                                        var t = title
                                        if (mouse.button === Qt.RightButton) {
                                            win.tryNavigate(function () {
                                                backend.selectShow(id)
                                                ctxMenu.openFor(id, mouse.x, mouse.y, rowItem, t)
                                            })
                                        } else if (backend.swapTarget) {
                                            backend.doSwap(id)
                                        } else {
                                            win.tryNavigate(function () { backend.selectShow(id) })
                                        }
                                    }
                                }
                                // 行尾：已固定常显 ✓（点它移出）；未固定悬浮出 →
                                // （点它加入）。选中行不常显勾（勾与选中显示互斥），
                                // 但悬浮时字形仍按真实状态走，不骗手。
                                Item {
                                    id: arrowSlot
                                    anchors.right: parent.right
                                    anchors.rightMargin: 16
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 24
                                    height: 24
                                    visible: checked || rowMa.containsMouse || arrowMa.containsMouse
                                    Text {
                                        anchors.centerIn: parent
                                        text: backend.checkedIds.indexOf(sid) >= 0 ? "✓" : "→"
                                        font.pixelSize: 14
                                        font.bold: backend.checkedIds.indexOf(sid) >= 0
                                        color: win.brand
                                    }
                                    MouseArea {
                                        id: arrowMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: backend.toggleCheck(sid)
                                    }
                                }
                            }

                            Text {
                                anchors.centerIn: parent
                                text: "没有符合条件的剧"
                                font.pixelSize: 13
                                color: win.faint
                                visible: listView.count === 0
                            }
                        }

                        Item {
                            id: sbTrack
                            anchors.right: parent.right
                            anchors.rightMargin: 3
                            anchors.top: parent.top
                            anchors.topMargin: 5
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 5
                            width: 7
                            visible: listView.contentHeight > listView.height && listView.height > 0
                            opacity: (listView.moving || listView.flicking || sbMa.pressed || sbMa.containsMouse) ? 1 : 0.4
                            Behavior on opacity { NumberAnimation { duration: 150 } }
                            Rectangle {
                                id: sbThumb
                                width: parent.width
                                radius: 3.5
                                color: win.faint
                                height: Math.max(30, listView.visibleArea.heightRatio * sbTrack.height)
                                y: listView.visibleArea.yPosition * sbTrack.height
                            }
                            MouseArea {
                                id: sbMa
                                anchors.fill: parent
                                hoverEnabled: true
                                property real startY: 0
                                property real startContentY: 0
                                onPressed: { startY = mouseY; startContentY = listView.contentY }
                                onPositionChanged: {
                                    if (pressed) {
                                        var range = listView.contentHeight - listView.height
                                        var track = sbTrack.height - sbThumb.height
                                        if (track > 0)
                                            listView.contentY = Math.max(0, Math.min(range, startContentY + (mouseY - startY) / track * range))
                                    }
                                }
                            }
                        }
                    }
                    Text {
                        text: "共 " + backend.filterCount + " 部剧"
                        font.pixelSize: 12
                        color: win.faint
                        leftPadding: 6
                    }
                }
                }

                // ===== center: detail =====
                Column {
                    width: parent.width - 168 - 290 - 330 - 36
                    height: parent.height
                    spacing: 8

                    Item {
                        width: parent.width
                        height: 30
                        Text {
                            id: detailTitle
                            objectName: "detailTitle"
                            anchors.left: parent.left
                            anchors.leftMargin: 2
                            anchors.verticalCenter: parent.verticalCenter
                            text: backend.gridActive ? "已选 " + backend.checkedCount + " 部" : backend.currentTitle
                            font.pixelSize: 19
                            font.bold: true
                            color: win.ink
                            elide: Text.ElideRight
                            width: Math.min(implicitWidth,
                                (backend.paged ? Math.min(parent.width - 196, parent.width / 2 - 36)
                                               : parent.width - 196)
                                - (backend.currentEn.length ? detailEn.implicitWidth + 8 : 0))
                        }
                        Text {
                            id: detailEn
                            anchors.left: detailTitle.right
                            anchors.leftMargin: 8
                            anchors.baseline: detailTitle.baseline
                            text: backend.currentEn
                            font.pixelSize: 13
                            color: win.sub
                            elide: Text.ElideRight
                            width: Math.min(implicitWidth,
                                backend.paged ? Math.max(0, parent.width / 2 - 44 - detailTitle.width)
                                               : implicitWidth)
                            visible: !backend.gridActive && backend.currentEn.length > 0
                        }
                        Row {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 8
                            visible: !backend.gridActive
                            IconBtn {
                                glyph: backend.favIds.indexOf(backend.currentId) >= 0 ? "★" : "☆"
                                glyphColor: backend.favIds.indexOf(backend.currentId) >= 0 ? win.brand : win.sub
                                enabledBtn: backend.hasCurrent
                                onClicked: backend.toggleFav(backend.currentId)
                            }
                            IconBtn {
                                glyph: "⧉"
                                enabledBtn: backend.hasCurrent
                                onClicked: backend.copyCurrentText()
                            }
                            SaButton {
                                text: "通讯录"
                                height: 30
                                enabledBtn: backend.hasCurrent
                                onClicked: vcfOverlay.open()
                            }
                            IconBtn {
                                glyph: "⛶"
                                enabledBtn: backend.hasCurrent && backend.qrError.length === 0
                                onClicked: fullOverlay.open()
                            }
                        }
                        // 分页圆点（Janes 2026-12-07）：选中剧未进显示列表时
                        // 标题行中间出现——点 1 看当前选中单码，点 2 看显示列表；
                        // 状态色瞬时切换，不渐变。
                        Row {
                            anchors.centerIn: parent
                            spacing: 8
                            visible: backend.paged
                            Repeater {
                                model: 2
                                delegate: Item {
                                    width: 22
                                    height: 22
                                    Rectangle {
                                        anchors.centerIn: parent
                                        width: 8
                                        height: 8
                                        radius: 4
                                        color: backend.displayPage === index ? win.brand : "#C3CEDA"
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: backend.setPage(index)
                                    }
                                }
                            }
                        }
                    }

                    Text {
                        width: parent.width
                        height: 16
                        leftPadding: 2
                        text: backend.gridActive ? "显示列表" : (backend.hasCurrent ? backend.currentCat : "")
                        font.pixelSize: 12
                        color: win.sub
                    }

                    // 视图切换滑动（Janes 2026-12-07）：单码页与显示
                    // 列表左右并排，切换时整页划过去，不瞬时跳变。
                    Item {
                        id: pageHost
                        width: parent.width
                        height: parent.height - 62
                        clip: true

                        Item {
                            id: singlePage
                            width: pageHost.width
                            height: pageHost.height
                            x: backend.gridActive ? -pageHost.width - 24 : 0
                            Behavior on x { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

                            Column {
                                anchors.fill: parent
                                spacing: 8

                    Item {
                        width: parent.width
                        height: singlePage.height - 96 - 32 - 16

                        Rectangle {
                            id: qrCard
                            width: Math.min(parent.width - 8, parent.height)
                            height: width
                            anchors.centerIn: parent
                            color: "#FFFFFF"
                            radius: 16
                            border.width: 1
                            border.color: win.border
                            visible: backend.hasCurrent && backend.qrError.length === 0
                            transform: Translate { id: qrShift }
                            Image {
                                id: qrImage
                                objectName: "qrImage"
                                anchors.fill: parent
                                anchors.margins: 10
                                source: backend.qrSource
                                fillMode: Image.PreserveAspectFit
                                smooth: false
                                cache: false
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: fullOverlay.open()
                            }
                            Connections {
                                target: backend
                                function onQrChanged() { qrAnim.restart() }
                            }
                            ParallelAnimation {
                                id: qrAnim
                                NumberAnimation { target: qrCard; property: "opacity"; from: 0.15; to: 1; duration: 240; easing.type: Easing.OutCubic }
                                NumberAnimation { target: qrCard; property: "scale"; from: 0.965; to: 1; duration: 240; easing.type: Easing.OutCubic }
                                NumberAnimation { target: qrShift; property: "x"; from: backend.navDir * 14; to: 0; duration: 240; easing.type: Easing.OutCubic }
                            }
                        }

                        Text {
                            anchors.centerIn: parent
                            width: parent.width - 60
                            horizontalAlignment: Text.AlignHCenter
                            text: backend.qrError
                            font.pixelSize: 14
                            color: "#C0392B"
                            wrapMode: Text.Wrap
                            visible: backend.qrError.length > 0
                        }
                        Text {
                            anchors.centerIn: parent
                            width: parent.width - 60
                            horizontalAlignment: Text.AlignHCenter
                            text: backend.qrMeta
                            font.pixelSize: 14
                            color: win.faint
                            wrapMode: Text.Wrap
                            visible: !backend.hasCurrent
                        }
                    }

                    Rectangle {
                        width: qrCard.width
                        anchors.horizontalCenter: parent.horizontalCenter
                        height: 96
                        radius: 10
                        color: "#E7EDF9"
                        border.color: "#D5DEEF"
                        border.width: 1
                        Flickable {
                            anchors.fill: parent
                            anchors.margins: 8
                            contentWidth: width
                            contentHeight: prevText.contentHeight
                            clip: true
                            Text {
                                id: prevText
                                width: parent.width
                                text: backend.currentTextHtml
                                textFormat: Text.StyledText
                                font.pixelSize: 13
                                color: win.ink
                                wrapMode: Text.Wrap
                            }
                        }
                    }

                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        height: 32
                        spacing: 10
                        SaButton {
                            text: "← 上一剧"
                            enabledBtn: backend.canPrev
                            onClicked: win.tryNavigate(function () { backend.step(-1) })
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: backend.posText
                            font.pixelSize: 12
                            color: win.sub
                        }
                        SaButton {
                            text: "下一剧 →"
                            enabledBtn: backend.canNext
                            onClicked: win.tryNavigate(function () { backend.step(1) })
                        }
                    }
                            }
                        }

                    // ===== 多选同屏：显示列表网格（>=2 部时替代单码区） =====
                    Rectangle {
                        id: multiCard
                        objectName: "multiGrid"
                        width: pageHost.width
                        height: pageHost.height
                        x: backend.gridActive ? 0 : pageHost.width + 24
                        Behavior on x { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
                        radius: 16
                        color: "#FFFFFF"
                        border.width: 1
                        border.color: win.border
                        property int cols: backend.checkedCount <= 2 ? Math.max(1, backend.checkedCount)
                                           : backend.checkedCount <= 4 ? 2 : 3
                        property int rows: Math.max(1, Math.ceil(backend.checkedCount / cols))
                        property real cellW: (width - 32 - (cols - 1) * 14) / cols
                        property real cellH: (height - 32 - (rows - 1) * 14) / rows
                        Grid {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 14
                            columns: multiCard.cols
                            Repeater {
                                model: backend.checkedModel
                                delegate: Item {
                                    id: cellItem
                                    required property string sid
                                    required property string title
                                    required property string en
                                    width: multiCard.cellW
                                    height: multiCard.cellH
                                    property real qrSide: Math.max(60, Math.min(width, height - 74))
                                    Text {
                                        id: cellTitle
                                        anchors.left: parent.left
                                        anchors.top: parent.top
                                        height: 30
                                        verticalAlignment: Text.AlignVCenter
                                        text: title
                                        font.pixelSize: 14
                                        font.bold: true
                                        color: win.ink
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth,
                                            cellItem.width - 40 - (en.length ? 50 : 0))
                                    }
                                    Text {
                                        id: cellEn
                                        anchors.left: cellTitle.right
                                        anchors.leftMargin: 6
                                        anchors.baseline: cellTitle.baseline
                                        text: en
                                        font.pixelSize: 11
                                        color: win.sub
                                        elide: Text.ElideRight
                                        width: Math.min(implicitWidth,
                                            Math.max(0, cellItem.width - 40
                                                - cellTitle.width - 6))
                                        visible: en.length > 0
                                    }
                                    IconBtn {
                                        anchors.right: parent.right
                                        anchors.top: parent.top
                                        glyph: "↔"
                                        glyphColor: win.ink
                                        primary: backend.swapTarget === sid
                                        onClicked: backend.beginSwap(sid)
                                    }
                                    Image {
                                        id: cellQr
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        anchors.top: parent.top
                                        anchors.topMargin: 30
                                        width: parent.qrSide
                                        height: parent.qrSide
                                        source: "image://qr/cell/" + sid + "/" + backend.qrTag
                                        fillMode: Image.PreserveAspectFit
                                        smooth: false
                                        cache: false
                                    }
                                    Text {
                                        anchors.centerIn: cellQr
                                        text: "文案太长，码装不下"
                                        font.pixelSize: 12
                                        color: "#C0392B"
                                        visible: cellQr.status === Image.Error
                                    }
                                    Row {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        anchors.top: cellQr.bottom
                                        anchors.topMargin: 10
                                        spacing: 6
                                        MiniBtn {
                                            text: "编辑"
                                            onClicked: win.tryNavigate(function () { backend.editCell(sid) })
                                        }
                                        MiniBtn {
                                            text: "删除"
                                            onClicked: backend.cellRemove(sid)
                                        }
                                    }
                                }
                            }
                        }
                    }
                    }
                }

                // ===== right: edit card =====
                Rectangle {
                    width: 330
                    height: parent.height
                    radius: 14
                    color: "#FFFFFF"
                    border.color: win.border
                    border.width: 1
                Column {
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 6
                    opacity: backend.hasEdit ? 1 : 0.45
                    Behavior on opacity { NumberAnimation { duration: 180 } }

                    Row {
                        spacing: 5
                        Item {
                            width: 16
                            height: 16
                            Text {
                                anchors.centerIn: parent
                                anchors.horizontalCenterOffset: win.gn("✎", 0)
                                anchors.verticalCenterOffset: win.gn("✎", 1)
                                text: "✎"
                                font.pixelSize: 12
                                color: win.sub
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "剧名"
                            font.pixelSize: 12
                            color: win.sub
                        }
                    }
                    SaField {
                        id: titleField
                        objectName: "titleField"
                        width: parent.width
                        onEdited: if (!win.loadingDraft) win.draftTitle = text
                    }
                    Row {
                        spacing: 5
                        Item {
                            width: 16
                            height: 16
                            Text {
                                anchors.centerIn: parent
                                anchors.horizontalCenterOffset: win.gn("Aa", 0)
                                anchors.verticalCenterOffset: win.gn("Aa", 1)
                                text: "Aa"
                                font.pixelSize: 12
                                color: win.sub
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "英文名"
                            font.pixelSize: 12
                            color: win.sub
                        }
                    }
                    SaField {
                        id: enField
                        width: parent.width
                        onEdited: if (!win.loadingDraft) win.draftEn = text
                    }
                    Row {
                        spacing: 5
                        Item {
                            width: 16
                            height: 16
                            Text {
                                anchors.centerIn: parent
                                anchors.horizontalCenterOffset: win.gn("#", 0)
                                anchors.verticalCenterOffset: win.gn("#", 1)
                                text: "#"
                                font.pixelSize: 12
                                color: win.sub
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "文案（正文 + 标签，一起贴进来）"
                            font.pixelSize: 12
                            color: win.sub
                        }
                    }
                    SaArea {
                        id: textArea
                        objectName: "textArea"
                        width: parent.width
                        height: Math.round(parent.height * 0.40)
                        onEdited: if (!win.loadingDraft) win.draftText = text
                    }
                    Item {
                        width: parent.width
                        height: 18
                        Text {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: "未保存"
                            font.pixelSize: 12
                            color: "#C0392B"
                            visible: win.dirty
                        }
                        Text {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: win.draftText.length + " 字"
                            font.pixelSize: 12
                            color: win.faint
                        }
                    }
                    Column {
                        id: tagsCol
                        width: parent.width
                        spacing: 6
                        Text { text: "常用标签"; font.pixelSize: 12; color: win.sub }
                        Flickable {
                            width: parent.width
                            height: Math.min(tagFlow.implicitHeight, 84)
                            contentWidth: width
                            contentHeight: tagFlow.implicitHeight
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                        Flow {
                            id: tagFlow
                            width: parent.width
                            spacing: 6
                            Repeater {
                                model: backend.commonTags
                                delegate: Rectangle {
                                    required property string modelData
                                    height: 24
                                    width: chipText.implicitWidth + 18
                                    radius: 12
                                    color: chipMa.containsMouse ? win.selBg : win.hoverBg
                                    border.color: win.border
                                    border.width: 1
                                    Text {
                                        id: chipText
                                        anchors.centerIn: parent
                                        text: modelData
                                        font.pixelSize: 12
                                        color: win.brand
                                    }
                                    MouseArea {
                                        id: chipMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: win.addTagToDraft(modelData)
                                    }
                                    Text {
                                        anchors.right: parent.right
                                        anchors.rightMargin: 5
                                        anchors.top: parent.top
                                        anchors.topMargin: 1
                                        text: "×"
                                        font.pixelSize: 11
                                        color: win.faint
                                        visible: chipMa.containsMouse
                                        MouseArea {
                                            anchors.fill: parent
                                            anchors.margins: -8
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: backend.removeTag(modelData)
                                        }
                                    }
                                }
                            }
                            Rectangle {
                                id: addChip
                                property bool editing: false
                                height: 24
                                width: editing ? 120 : 30
                                radius: 12
                                color: editing ? "#FFFFFF" : (addMa.containsMouse ? win.selBg : "transparent")
                                border.color: editing ? win.brand : win.border
                                border.width: 1
                                Behavior on width { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                                Text {
                                    anchors.centerIn: parent
                                    text: "+"
                                    font.pixelSize: 13
                                    color: win.sub
                                    visible: !addChip.editing
                                }
                                TextInput {
                                    id: tagInput
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 6
                                    verticalAlignment: TextInput.AlignVCenter
                                    font.pixelSize: 12
                                    color: win.ink
                                    visible: addChip.editing
                                    clip: true
                                    onAccepted: { backend.addTag(text); text = ""; addChip.editing = false }
                                    onActiveFocusChanged: if (!activeFocus && addChip.editing) { if (text.trim().length > 0) backend.addTag(text); text = ""; addChip.editing = false }
                                }
                                MouseArea {
                                    id: addMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    enabled: !addChip.editing
                                    onClicked: { addChip.editing = true; tagInput.forceActiveFocus() }
                                }
                            }
                        }
                        }
                    }
                }
                }
            }

            // ---------- settings (one page: about + updates; overlays body, slides in) ----------
            Rectangle {
                id: settingsCard
                width: parent.width
                height: parent.height
                visible: false
                radius: 12
                color: "#FFFFFF"
                border.color: win.border
                border.width: 1
                transform: Translate { id: setSlide; x: 2400; y: -(settingsCard.height + 10) }
                MouseArea { anchors.fill: parent; onClicked: {} onWheel: {} }
                Rectangle {
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.leftMargin: 14
                    anchors.topMargin: 12
                    width: 76
                    height: 32
                    radius: 6
                    color: backMa.containsMouse ? win.hoverBg : "transparent"
                    Row {
                        anchors.centerIn: parent
                        spacing: 6
                        Text { text: "←"; font.pixelSize: 13; color: win.sub; anchors.verticalCenter: parent.verticalCenter }
                        Text { text: "返回"; font.pixelSize: 13; color: win.ink; anchors.verticalCenter: parent.verticalCenter }
                    }
                    MouseArea { id: backMa; anchors.fill: parent; hoverEnabled: true; onClicked: win.closeSettings() }
                }
                Column {
                    anchors.centerIn: parent
                    width: 560
                    spacing: 0
                    Column {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 10
                        Item {
                            width: 220; height: 103
                            anchors.horizontalCenter: parent.horizontalCenter
                            Image {
                                anchors.fill: parent
                                source: backend.bandLogoUrl
                                fillMode: Image.PreserveAspectFit
                                smooth: true
                                visible: !backend.appDlActive
                            }
                            Image {
                                anchors.fill: parent
                                source: backend.bandLogoGreyUrl
                                fillMode: Image.PreserveAspectFit
                                smooth: true
                                visible: backend.appDlActive
                            }
                            Item {
                                height: parent.height
                                clip: true
                                visible: backend.appDlActive
                                width: parent.width
                                       * Math.max(0, backend.appUpdateProgress)
                                Behavior on width {
                                    NumberAnimation { duration: 120 }
                                }
                                Image {
                                    width: 220; height: 103
                                    source: backend.bandLogoUrl
                                    fillMode: Image.PreserveAspectFit
                                    smooth: true
                                }
                            }
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: backend.appDlActive
                                  ? ("正在程序更新 "
                                     + Math.round(backend.appUpdateProgress
                                                  * 100) + "%")
                                  : "各剧发布文案与标签集成一处，点选出码，扫码复制即可分发"
                            font.pixelSize: 13
                            color: backend.appDlActive ? win.brand : win.sub
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: "Created By Ryoki"
                            font.pixelSize: 12
                            color: win.faint
                        }
                    }
                    Item { width: 1; height: 20 }
                    Rectangle { width: parent.width; height: 1; color: win.border }
                    Item {
                        width: parent.width
                        height: 64
                        Column {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3
                            Text { text: "程序更新"; font.pixelSize: 14; color: win.ink }
                            Text {
                                font.pixelSize: 12
                                color: win.sub
                                text: backend.appDlActive
                                      ? "正在下载新版 " + backend.appRemote + "…"
                                      : backend.appRestartNeeded
                                        ? "已更新到 " + backend.appRemote + "，重启后生效"
                                        : backend.appUpdateAvailable
                                          ? "当前版本 " + backend.appBuild + " · 有新版 " + backend.appRemote + " 可用"
                                          : "当前版本 " + backend.appBuild
                            }
                        }
                        Row {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 8
                            SaButton {
                                text: "检查更新"
                                visible: !backend.appRestartNeeded
                                onClicked: backend.checkAppUpdateNow()
                            }
                            SaButton {
                                text: "更新程序"
                                primary: true
                                enabledBtn: !backend.appDlActive
                                visible: backend.appUpdateAvailable
                                onClicked: backend.applyAppUpdate()
                            }
                            SaButton {
                                text: "立即重启"
                                primary: true
                                visible: backend.appRestartNeeded
                                onClicked: backend.restartApp()
                            }
                        }
                    }
                    Rectangle { width: parent.width; height: 1; color: win.border }
                    Item {
                        width: parent.width
                        height: 64
                        Column {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3
                            Text { text: "文案库"; font.pixelSize: 14; color: win.ink }
                            Text {
                                font.pixelSize: 12
                                color: win.sub
                                text: "第 " + backend.rev + " 版 · 共 " + backend.catCounts.all + " 部剧"
                            }
                        }
                        SaButton {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: "刷新文案库"
                            glyph: "⟳"
                            onClicked: backend.refreshLibrary()
                        }
                    }
                    Rectangle { width: parent.width; height: 1; color: win.border }
                    // 公共盘监视（Janes 2026-12-14）：三类路径预置，
                    // 新剧自动进待搜清单推云端。
                    Column {
                        width: parent.width
                        spacing: 8
                        topPadding: 14
                        Row {
                            width: parent.width
                            spacing: 8
                            Column {
                                width: parent.width - 220
                                spacing: 3
                                Text { text: "公共盘新剧监视"; font.pixelSize: 14; color: win.ink }
                                Text {
                                    width: parent.width
                                    font.pixelSize: 12; color: win.sub
                                    elide: Text.ElideRight
                                    text: backend.watchStatus.length
                                          ? backend.watchStatus
                                          : "启动和每 30 分钟扫描，新剧自动待搜"
                                }
                            }
                            SaButton {
                                text: "立即扫描"
                                onClicked: backend.scanWatchNow()
                            }
                            SaButton {
                                text: "推送待搜 " + backend.watchPendingCount
                                primary: true
                                enabledBtn: backend.watchPendingCount > 0
                                onClicked: backend.pushPending()
                            }
                        }
                        Repeater {
                            model: backend.watchDirs
                            Row {
                                width: parent.width
                                spacing: 8
                                Text {
                                    width: 36
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.cat
                                    font.pixelSize: 12; color: win.brand
                                }
                                Text {
                                    width: parent.width - 36 - 150
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.path
                                    font.pixelSize: 12; color: win.sub
                                    elide: Text.ElideMiddle
                                }
                                SaButton {
                                    text: "改"
                                    onClicked: {
                                        watchDialog.editIndex = index
                                        watchDialog.cat = modelData.cat
                                        watchDialog.open()
                                    }
                                }
                                SaButton {
                                    text: "删"
                                    onClicked: backend.removeWatchDir(index)
                                }
                            }
                        }
                        Row {
                            spacing: 8
                            SaButton {
                                id: watchCatBtn
                                property int catIdx: 0
                                text: "分类：" + ["美剧", "动漫", "综艺"][catIdx]
                                onClicked: catIdx = (catIdx + 1) % 3
                            }
                            SaButton {
                                text: "添加监视文件夹"
                                onClicked: {
                                    watchDialog.editIndex = -1
                                    watchDialog.cat =
                                        ["美剧", "动漫", "综艺"][watchCatBtn.catIdx]
                                    watchDialog.open()
                                }
                            }
                        }
                        Repeater {
                            model: backend.watchItems.slice(0, 8)
                            Row {
                                width: parent.width
                                spacing: 8
                                Text {
                                    width: 64
                                    anchors.verticalCenter: parent.verticalCenter
                                    font.pixelSize: 12
                                    color: modelData.status === "pending"
                                           ? win.brand : "#B7791F"
                                    text: modelData.cat + " · "
                                          + (modelData.status === "pending"
                                             ? "待搜" : "待确认")
                                }
                                Text {
                                    width: parent.width - 64 - 150
                                    anchors.verticalCenter: parent.verticalCenter
                                    font.pixelSize: 12; color: win.ink
                                    elide: Text.ElideRight
                                    text: modelData.name
                                          + (modelData.folder !== modelData.name
                                             ? "（" + modelData.folder + "）" : "")
                                }
                                SaButton {
                                    text: "确认"
                                    visible: modelData.status !== "pending"
                                    onClicked: backend.confirmWatchItem(modelData.key)
                                }
                                SaButton {
                                    text: "忽略"
                                    onClicked: backend.ignoreWatchItem(modelData.key)
                                }
                            }
                        }
                    }
                }
            }

            }

            // ---------- status bar ----------
            Item {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 44
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    height: 1
                    color: win.border
                }
                Text {
                    id: statusLabel
                    objectName: "statusLabel"
                    anchors.left: parent.left
                    anchors.leftMargin: 16
                    anchors.right: statusCluster.left
                    anchors.rightMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: backend.statusText
                    font.pixelSize: 12
                    color: win.sub
                    elide: Text.ElideRight
                        Connections {
                            target: backend
                            function onStatusChanged() { statusAnim.restart() }
                        }
                        SequentialAnimation {
                            id: statusAnim
                            NumberAnimation { target: statusLabel; property: "opacity"; to: 0.3; duration: 60 }
                            NumberAnimation { target: statusLabel; property: "opacity"; to: 1; duration: 180; easing.type: Easing.OutCubic }
                        }
                }
                Row {
                    id: statusCluster
                    visible: !win.settingsOpen
                    anchors.right: parent.right
                    anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "第 " + backend.rev + " 版"
                        font.pixelSize: 12
                        color: win.faint
                    }
                    SaButton {
                        text: "删除这部剧"
                        glyph: "✕"
                        enabledBtn: backend.hasEdit
                        onClicked: {
                            delBox.targetId = ""
                            delBox.message = "删除「" + backend.editTitle + "」？"
                            delBox.open()
                        }
                    }
                    SaButton {
                        text: "重置"
                        glyph: "⟲"
                        enabledBtn: win.dirty
                        onClicked: win.loadDraft()
                    }
                    SaButton {
                        text: "保存"
                        glyph: "▤"
                        primary: true
                        enabledBtn: win.dirty
                        onClicked: {
                            var err = backend.saveShow(win.draftTitle, win.draftEn,
                                                       backend.editCat, win.draftText)
                            if (err === "empty-title") {
                                infoBox.heading = "#FYP"
                                infoBox.message = "剧名不能为空"
                                infoBox.open()
                            } else {
                                win.loadDraft()
                            }
                        }
                    }
                }
            }

        }
        }

        Timer {
            id: focusTimer
            interval: 60
            onTriggered: { titleField.forceActiveFocus(); }
        }

        // ---------- right-click menu ----------
        Item {
            id: ctxMenu
            property string targetId: ""
            property string targetTitle: ""
            property real px: 0
            property real py: 0
            anchors.fill: parent
            visible: false
            opacity: 0
            z: 80
            function openFor(id, x, y, item, title) {
                targetId = id
                targetTitle = title || ""
                var p = item.mapToItem(ctxMenu, x, y)
                px = Math.min(p.x, width - 150)
                py = Math.min(p.y, height - 158)
                visible = true
                ctxIn.restart()
            }
            function hide() { visible = false; opacity = 0 }
            NumberAnimation { id: ctxIn; target: ctxMenu; property: "opacity"; to: 1; duration: 140; easing.type: Easing.OutCubic }
            MouseArea { anchors.fill: parent; onClicked: ctxMenu.hide() }
            Rectangle {
                x: ctxMenu.px
                y: ctxMenu.py
                width: 140
                height: 144
                color: "#FFFFFF"
                border.color: win.border
                border.width: 1
                Column {
                    anchors.fill: parent
                    anchors.margins: 4
                    Repeater {
                        model: ["复制剧名", (backend.favIds.indexOf(ctxMenu.targetId) >= 0 ? "移出常用" : "加入常用"), (backend.checkedIds.indexOf(ctxMenu.targetId) >= 0 ? "移出显示列表" : "加入显示列表"), "删除这部剧"]
                        delegate: Rectangle {
                            required property string modelData
                            required property int index
                            width: parent.width
                            height: 34
                            color: mMa.containsMouse ? win.selBg : "transparent"
                            Text {
                                anchors.left: parent.left
                                anchors.leftMargin: 10
                                anchors.verticalCenter: parent.verticalCenter
                                text: modelData
                                font.pixelSize: 13
                                color: index === 3 ? "#C0392B" : win.ink
                            }
                            MouseArea {
                                id: mMa
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    var id = ctxMenu.targetId
                                    ctxMenu.hide()
                                    if (index === 0) {
                                        backend.copyDisp(id)
                                    } else if (index === 1) {
                                        backend.toggleFav(id)
                                    } else if (index === 2) {
                                        backend.toggleCheck(id)
                                    } else {
                                        delBox.targetId = id
                                        delBox.message = "删除「" + ctxMenu.targetTitle + "」？"
                                        delBox.open()
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ---------- fullscreen QR ----------
        Item {
            id: fullOverlay
            anchors.fill: parent
            visible: false
            opacity: 0
            z: 70
            function open() {
                visible = true
                fullIn.restart()
                win.visibility = Window.FullScreen
            }
            function close() {
                win.visibility = Window.Windowed
                fullOut.restart()
            }
            NumberAnimation { id: fullIn; target: fullOverlay; property: "opacity"; to: 1; duration: 200; easing.type: Easing.OutCubic }
            SequentialAnimation {
                id: fullOut
                NumberAnimation { target: fullOverlay; property: "opacity"; to: 0; duration: 150 }
                ScriptAction { script: fullOverlay.visible = false }
            }
            Rectangle { anchors.fill: parent; color: "#FFFFFF" }
            Column {
                anchors.centerIn: parent
                spacing: 14
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 10
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: backend.currentTitle
                        font.pixelSize: 26
                        font.bold: true
                        color: win.ink
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: backend.currentEn
                        font.pixelSize: 16
                        color: win.sub
                        visible: backend.currentEn.length > 0
                    }
                }
                Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(win.width, win.height) * 0.72
                    height: width
                    source: backend.qrFullSource
                    fillMode: Image.PreserveAspectFit
                    smooth: false
                    cache: false
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "点击任意处关闭"
                    font.pixelSize: 13
                    color: win.faint
                }
            }
            MouseArea { anchors.fill: parent; onClicked: fullOverlay.close() }
        }
    }

    // ---------- frameless resize edges ----------
    MouseArea {
        anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: 5; cursorShape: Qt.SizeHorCursor
        onPressed: win.startSystemResize(Qt.LeftEdge)
    }
    MouseArea {
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: 5; cursorShape: Qt.SizeHorCursor
        onPressed: win.startSystemResize(Qt.RightEdge)
    }
    MouseArea {
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        height: 5; cursorShape: Qt.SizeVerCursor
        onPressed: win.startSystemResize(Qt.TopEdge)
    }
    MouseArea {
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: 5; cursorShape: Qt.SizeVerCursor
        onPressed: win.startSystemResize(Qt.BottomEdge)
    }

    // ---------- 手机版安装入口（伪装 App，与扫码通道并存） ----------
    Item {
        id: installOverlay
        objectName: "installOverlay"
        anchors.fill: parent
        visible: false
        opacity: 0
        z: 90
        function open() { visible = true; instIn.restart() }
        function close() { instOut.restart() }
        NumberAnimation { id: instIn; target: installOverlay; property: "opacity"; to: 1; duration: 160; easing.type: Easing.OutCubic }
        SequentialAnimation {
            id: instOut
            NumberAnimation { target: installOverlay; property: "opacity"; to: 0; duration: 130; easing.type: Easing.OutCubic }
            ScriptAction { script: installOverlay.visible = false }
        }
        Rectangle { anchors.fill: parent; color: "#000000"; opacity: 0.32 }
        MouseArea { anchors.fill: parent; onClicked: installOverlay.close() }
        Rectangle {
            width: 380
            height: instCol.implicitHeight + 44
            anchors.centerIn: parent
            radius: 16
            color: "#FFFFFF"
            border.color: win.border
            border.width: 1
            MouseArea { anchors.fill: parent }
            Column {
                id: instCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 22
                spacing: 12
                Text {
                    text: "手机版 #FYP"
                    font.pixelSize: 16
                    font.bold: true
                    color: win.ink
                }
                Text {
                    width: parent.width
                    text: "手机扫一次码存到主屏幕，之后自己选剧、复制、隔空投送，文案自动更新。不用装 App，与扫码拿文案并存，按习惯用。"
                    font.pixelSize: 13
                    color: win.sub
                    wrapMode: Text.Wrap
                    lineHeight: 1.35
                }
                Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 220
                    height: 220
                    source: backend.installQrSource
                    fillMode: Image.PreserveAspectFit
                    smooth: false
                    cache: false
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: "iPhone：Safari 扫码 → 分享 → 添加到主屏幕\n安卓：浏览器菜单 → 添加到主屏幕"
                    font.pixelSize: 12
                    color: win.faint
                    wrapMode: Text.Wrap
                    lineHeight: 1.4
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: backend.pwaUrl
                    font.pixelSize: 11
                    color: win.brand
                    elide: Text.ElideMiddle
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 8
                    SaButton {
                        text: "复制链接"
                        onClicked: backend.copyPwaUrl()
                    }
                    SaButton {
                        text: "知道了"
                        primary: true
                        onClicked: installOverlay.close()
                    }
                }
            }
        }
    }

    // ---------- 通讯录（与手机版一致：名字 = 文案+标签） ----------
    Item {
        id: vcfOverlay
        objectName: "vcfOverlay"
        anchors.fill: parent
        visible: false
        opacity: 0
        z: 90
        function open() { visible = true; vcfIn.restart() }
        function close() { vcfOut.restart() }
        NumberAnimation { id: vcfIn; target: vcfOverlay; property: "opacity"; to: 1; duration: 160; easing.type: Easing.OutCubic }
        SequentialAnimation {
            id: vcfOut
            NumberAnimation { target: vcfOverlay; property: "opacity"; to: 0; duration: 130; easing.type: Easing.OutCubic }
            ScriptAction { script: vcfOverlay.visible = false }
        }
        Rectangle { anchors.fill: parent; color: "#000000"; opacity: 0.32 }
        MouseArea { anchors.fill: parent; onClicked: vcfOverlay.close() }
        Rectangle {
            width: 380
            height: vcfCol.implicitHeight + 44
            anchors.centerIn: parent
            radius: 16
            color: "#FFFFFF"
            border.color: win.border
            border.width: 1
            MouseArea { anchors.fill: parent }
            Column {
                id: vcfCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 22
                spacing: 12
                Text {
                    text: "存通讯录"
                    font.pixelSize: 16
                    font.bold: true
                    color: win.ink
                }
                Text {
                    width: parent.width
                    text: "手机扫码直接存通讯录，名字就是文案+标签，以后不用复制。也可以保存联系人文件，隔空投送给对方存。"
                    font.pixelSize: 13
                    color: win.sub
                    wrapMode: Text.Wrap
                    lineHeight: 1.35
                }
                Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 220
                    height: 220
                    source: backend.vcfQrSource
                    fillMode: Image.PreserveAspectFit
                    smooth: false
                    cache: false
                    visible: backend.vcfQrError.length === 0
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: backend.vcfQrError
                    font.pixelSize: 12
                    color: win.faint
                    wrapMode: Text.Wrap
                    visible: backend.vcfQrError.length > 0
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 8
                    SaButton {
                        text: "保存联系人文件"
                        onClicked: vcfDialog.open()
                    }
                    SaButton {
                        text: "知道了"
                        primary: true
                        onClicked: vcfOverlay.close()
                    }
                }
            }
        }
    }

    // ---------- dialogs ----------
    OverlayBox {
        id: discardBox
        objectName: "discardBox"
        heading: "#FYP"
        message: "当前文案还没保存，切换后会丢弃修改。继续？"
        confirmText: "丢弃并继续"
        cancelText: "留下编辑"
        danger: true
        onConfirmed: {
            var fn = win.pendingAction
            win.pendingAction = null
            win.loadDraft()
            if (fn) fn()
        }
    }

    OverlayBox {
        id: delBox
        property string targetId: ""
        heading: "#FYP"
        confirmText: "删除"
        danger: true
        onConfirmed: backend.deleteShow(delBox.targetId.length ? delBox.targetId : backend.editId)
    }

    OverlayBox {
        id: infoBox
        infoOnly: true
    }

    OverlayBox {
        id: restartBox
        heading: "#FYP"
        message: "程序已更新，重启后生效。"
        confirmText: "立即重启"
        cancelText: "稍后"
        onConfirmed: backend.restartApp()
    }

    // 令牌输入（发布时无令牌才出现）
    Item {
        id: tokenBox
        anchors.fill: parent
        visible: false
        opacity: 0
        z: 95
        function open() { visible = true; tokenIn.restart(); tokenField.text = ""; tokenField.forceActiveFocus() }
        function close() { tokenOut.restart() }
        ParallelAnimation {
            id: tokenIn
            NumberAnimation { target: tokenBox; property: "opacity"; to: 1; duration: 160; easing.type: Easing.OutCubic }
            NumberAnimation { target: tokenCard; property: "scale"; from: 0.97; to: 1; duration: 180; easing.type: Easing.OutCubic }
        }
        SequentialAnimation {
            id: tokenOut
            NumberAnimation { target: tokenBox; property: "opacity"; to: 0; duration: 130 }
            ScriptAction { script: tokenBox.visible = false }
        }
        Rectangle { anchors.fill: parent; color: "#000000"; opacity: 0.32 }
        MouseArea { anchors.fill: parent }
        Rectangle {
            id: tokenCard
            width: 400
            height: 178
            anchors.centerIn: parent
            color: "#FFFFFF"
            border.color: win.border
            border.width: 1
            Column {
                anchors.fill: parent
                anchors.margins: 22
                spacing: 12
                Text { text: "发布文案库"; font.pixelSize: 15; font.bold: true; color: win.ink }
                Text {
                    width: parent.width
                    text: "输入 HF 发布令牌（Write，只保存在本机）："
                    font.pixelSize: 13; color: win.sub; wrapMode: Text.Wrap
                }
                SaField {
                    id: tokenField
                    width: parent.width
                    echoMode: TextInput.Password
                }
                Row {
                    anchors.right: parent.right
                    spacing: 8
                    SaButton { text: "取消"; onClicked: tokenBox.close() }
                    SaButton {
                        text: "发布"
                        primary: true
                        onClicked: { tokenBox.close(); backend.setTokenAndPublish(tokenField.text) }
                    }
                }
            }
        }
    }

    FolderDialog {
        id: watchDialog
        property int editIndex: -1
        property string cat: "美剧"
        title: "选择公共盘监视文件夹"
        onAccepted: {
            if (editIndex >= 0)
                backend.updateWatchDir(editIndex, selectedFolder.toString(), cat)
            else
                backend.addWatchDir(selectedFolder.toString(), cat)
        }
    }

    FileDialog {
        id: importDialog
        title: "导入文案库"
        fileMode: FileDialog.OpenFile
        nameFilters: ["文案库 (*.json)", "所有文件 (*)"]
        onAccepted: {
            var err = backend.importLibrary(win.urlToPath(selectedFile))
            if (err) {
                infoBox.heading = "#FYP"
                infoBox.message = err
                infoBox.open()
            }
        }
    }

    FileDialog {
        id: exportDialog
        title: "导出文案库"
        fileMode: FileDialog.SaveFile
        nameFilters: ["文案库 (*.json)"]
        currentFile: backend.exportUrl
        onAccepted: {
            var err = backend.exportLibrary(win.urlToPath(selectedFile))
            if (err) {
                infoBox.heading = "#FYP"
                infoBox.message = err
                infoBox.open()
            }
        }
    }

    FileDialog {
        id: vcfDialog
        title: "保存联系人文件"
        fileMode: FileDialog.SaveFile
        nameFilters: ["联系人 (*.vcf)"]
        currentFile: backend.vcfUrl
        onAccepted: {
            var err = backend.saveVcf(win.urlToPath(selectedFile))
            if (err) {
                infoBox.heading = "#FYP"
                infoBox.message = err
                infoBox.open()
            } else {
                vcfOverlay.close()
            }
        }
    }
}
