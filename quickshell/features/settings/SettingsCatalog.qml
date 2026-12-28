pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.theme
import qs.services
import "../../logic/catalog.mjs" as Rules
import "../../logic/game-adapters.mjs" as Adapters
import "../../logic/store-templates.mjs" as Templates

Item {
    id: root
    required property var services
    // Fixtures supply the same page contract without processes or network access.
    readonly property alias detailSheet: details
    property var backend: null
    readonly property var catalog: backend || controller
    property string query: ""
    property string filter: "all"
    property var chosen: null
    property var candidate: null
    property bool installedNow: false
    property string notice: ""
    readonly property var availableEntries: catalog.entries.concat(Templates.templates)
    readonly property var shown: Rules.matching(availableEntries, query, filter)
    readonly property bool isTemplate: chosen?.kind === "automation"
    readonly property var themeDocument: chosen?.kind === "theme" ? candidate?.manifest || current?.document || null : null
    readonly property var templatePreview: isTemplate && root.recipes.preview?.id === chosen.id ? root.recipes.preview : null
    readonly property var current: chosen ? catalog.installed.find(item => item.id === chosen.id && item.kind === chosen.kind) || null : null
    readonly property bool locked: services.preview || services.safeMode
    readonly property bool presented: visible && (!services.settings || services.settings.open === undefined || services.settings.open)
    implicitHeight: body.implicitHeight
    objectName: "settings-panel-catalog"
    function t(source, args) {
        return services.text(source, args);
    }
    function show(entry) {
        chosen = entry.kind === "automation" ? Templates.templateFor(entry.id) : Rules.entryMetadata(entry);
        if (!chosen)
            return;
        if (isTemplate)
            root.recipes.review(chosen.id);
        candidate = null;
        installedNow = false;
        notice = "";
        catalog.problem = "";
        details.open();
    }
    function inspect() {
        const entry = chosen;
        catalog.inspect(entry, function (reply) {
            if (details.opened && root.chosen === entry && reply.ok)
                root.candidate = reply;
        });
    }
    function install() {
        catalog.install(candidate, function (reply) {
            if (reply.ok) {
                root.installedNow = true;
                root.candidate = null;
                root.notice = root.t("Installed");
            } else if (["consent-changed", "expired"].indexOf(reply.reason) >= 0)
                root.candidate = null;
        });
    }
    function permissionText(line) {
        if (line.source)
            return t(line.source, {
                name: line.name || ""
            });
        return t(line.text, line.args);
    }
    function errorText(reason) {
        return t(Rules.reasonText(reason));
    }
    onPresentedChanged: if (!presented)
        details.close()

    function valueText(value) {
        return typeof value === "boolean" ? t(value ? "On" : "Off") : value === "smooth" ? t("Smooth") : value === "jelly" ? t("Jelly") : String(value);
    }
    function recipeNotice(reason) {
        return t(({
                applied: "Template applied",
                undone: "Changes undone",
                unchanged: "Already configured",
                conflict: "Settings changed. Review again.",
                unavailable: "Settings are not ready",
                io: "Could not save settings"
            })[reason] || "Could not save settings");
    }
    readonly property var recipes: services.storeTemplates || fallbackRecipes
    StoreTemplates {
        id: fallbackRecipes
        services: root.services
    }
    Catalog {
        id: controller
        services: root.services
        active: root.presented && !root.backend
    }

    Column {
        id: body
        width: parent.width
        spacing: Metrics.space3
        PentadTextField {
            objectName: "catalog-search"
            width: parent.width
            accessibleName: root.t("Search Store")
            placeholderText: accessibleName
            onTextChanged: root.query = text
        }
        Flow {
            width: parent.width
            spacing: Metrics.space2
            Repeater {
                model: Rules.filters.concat([
                    {
                        id: "automation",
                        label: "Automations"
                    }
                ])
                delegate: PentadChip {
                    required property var modelData
                    objectName: "catalog-filter-" + modelData.id
                    text: root.t(modelData.label)
                    checked: root.filter === modelData.id
                    onToggled: root.filter = modelData.id
                }
            }
        }
        PentadText {
            objectName: "catalog-status"
            width: parent.width
            visible: root.locked || root.catalog.loading || root.catalog.offline
            text: root.locked ? root.t("Unavailable in safe mode") : root.catalog.loading ? root.t("Loading…") : root.t("Offline · saved catalog")
            role: "caption"
            color: Theme.tokens.textMuted
        }
        Grid {
            id: grid
            objectName: "catalog-grid"
            width: parent.width
            columns: width >= 840 ? 3 : width >= 520 ? 2 : 1
            spacing: Metrics.settingsCardGap
            Repeater {
                model: root.shown
                delegate: Item {
                    id: card
                    required property var modelData
                    width: Math.max(1, (grid.width - grid.spacing * (grid.columns - 1)) / grid.columns)
                    height: Metrics.controlLarge * 3
                    ContinuousSurface {
                        anchors.fill: parent
                        fill: Theme.tokens.surfaceRaised
                        extent: Metrics.radiusCard
                    }
                    Column {
                        id: cardBody
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: Metrics.space3
                        spacing: Metrics.space1
                        Row {
                            width: parent.width
                            spacing: Metrics.space2
                            Rectangle {
                                width: Metrics.controlSmall + Metrics.space2
                                height: width
                                radius: Metrics.radiusSmall
                                color: Theme.tokens.surfaceOverlay
                                PentadIcon {
                                    anchors.centerIn: parent
                                    source: card.modelData.kind === "automation" ? Qt.resolvedUrl("../../assets/icons/material/shield-symbolic.svg") : Rules.iconUrl(card.modelData, Qt.resolvedUrl("../../assets/icons/material/"))
                                    pixelSize: Metrics.panelIcon
                                }
                            }
                            Column {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - Metrics.controlSmall - 2 * Metrics.space2
                                PentadText {
                                    width: parent.width
                                    text: root.t(card.modelData.name)
                                    solid: true
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                    wrapMode: Text.NoWrap
                                }
                                PentadText {
                                    width: parent.width
                                    text: card.modelData.author + (card.modelData.kind === "automation" ? " · " + root.t("Built in") : " · " + root.t(({
                                                widget: "Widget",
                                                theme: "Theme",
                                                adapter: "Game",
                                                translation: "Translation"
                                            })[card.modelData.kind] || ""))
                                    solid: true
                                    role: "caption"
                                    color: Theme.tokens.textMuted
                                    elide: Text.ElideRight
                                    wrapMode: Text.NoWrap
                                }
                            }
                        }
                        PentadText {
                            width: parent.width
                            text: root.t(card.modelData.summary)
                            role: "caption"
                            color: Theme.tokens.textMuted
                            elide: Text.ElideRight
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                        }
                    }
                    PentadButton {
                        objectName: "catalog-card-" + card.modelData.id
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.margins: Metrics.space3
                        controlHeight: Metrics.controlSmall
                        text: card.modelData.kind === "automation" ? root.t("Review") : root.t(Rules.entryState(card.modelData, root.catalog.installed))
                        accessibleName: root.t("Details for {name}", {
                            name: card.modelData.name
                        })
                        restFill: Theme.tokens.surfaceOverlay
                        onClicked: root.show(card.modelData)
                    }
                }
            }
        }
        PentadText {
            objectName: "catalog-empty"
            visible: !root.catalog.loading && !root.shown.length
            width: parent.width
            text: root.availableEntries.length ? root.t("Nothing found") : root.t("No catalog entries")
            color: Theme.tokens.textMuted
        }
        PentadButton {
            visible: root.catalog.offline && !root.locked
            controlHeight: Metrics.controlSmall
            text: root.t("Try again")
            onClicked: root.catalog.refresh()
        }
        PentadButton {
            objectName: "catalog-undo"
            visible: !!root.catalog.undoLook
            variant: "quiet"
            text: root.t("Undo")
            requestedEnabled: !root.locked && !root.catalog.pendingSave
            onClicked: root.catalog.undo()
        }
        PentadButton {
            objectName: "store-automation-undo"
            visible: !!root.recipes.lastUndo
            text: root.t("Undo automation")
            variant: "quiet"
            requestedEnabled: !root.locked && !root.recipes.busy
            onClicked: root.recipes.undo(true)
        }
        PentadText {
            visible: root.recipes.notice !== "" && !details.opened
            width: parent.width
            text: root.recipeNotice(root.recipes.notice)
            role: "caption"
            color: Theme.tokens.textMuted
        }
        // Keep installed data packages reachable when an entry leaves the hosted index.
        Repeater {
            model: root.catalog.installed.filter(item => (item.kind === "theme" || item.kind === "translation") && !root.catalog.entries.some(entry => entry.id === item.id && entry.kind === item.kind))
            delegate: PentadButton {
                required property var modelData
                width: Math.min(implicitWidth, body.width)
                controlHeight: Metrics.controlSmall
                text: root.t(modelData.name)
                onClicked: root.show(modelData)
            }
        }
        PentadText {
            visible: root.catalog.problem !== "" && !details.opened
            width: parent.width
            text: root.errorText(root.catalog.problem)
            color: Theme.tokens.error
        }
    }

    PentadPopup {
        id: details
        objectName: "catalog-details"
        parent: Overlay.overlay
        modal: true
        anchors.centerIn: parent
        width: Math.min(parent ? parent.width - Metrics.space4 : root.width, 560)
        height: Math.min(parent ? parent.height - Metrics.space4 : 640, sheet.implicitHeight + 2 * padding)
        padding: Metrics.space4
        onClosed: {
            root.candidate = null;
            if (typeof root.catalog.cancelInspection === "function")
                root.catalog.cancelInspection();
        }
        contentItem: Flickable {
            clip: true
            contentHeight: sheet.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: sheet
                width: parent.width
                spacing: Metrics.space3
                PentadText {
                    width: parent.width
                    role: "title"
                    text: root.chosen ? root.t(root.chosen.name) : ""
                }
                PentadText {
                    width: parent.width
                    text: root.chosen ? root.t(root.chosen.summary) : ""
                }
                PentadText {
                    width: parent.width
                    role: "caption"
                    text: root.chosen ? root.chosen.author + " · " + (root.isTemplate ? root.t("Built in") + " · v" + root.chosen.version : root.chosen.license) : ""
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    width: parent.width
                    role: "caption"
                    visible: !root.isTemplate
                    text: root.chosen && !root.isTemplate ? root.t("Reviewed commit: {commit}", {
                        commit: root.chosen.commit
                    }) : ""
                    wrapMode: Text.WrapAnywhere
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    width: parent.width
                    role: "caption"
                    visible: !root.isTemplate
                    text: root.t("Listed means this commit was reviewed. Install only from people you trust.")
                    color: Theme.tokens.textMuted
                }
                PentadButton {
                    visible: !root.isTemplate
                    text: root.t("Repository")
                    controlHeight: Metrics.controlSmall
                    variant: "quiet"
                    onClicked: if (root.chosen && Rules.validRepository(root.chosen.url))
                        Qt.openUrlExternally(root.chosen.url)
                }
                PentadText {
                    visible: !root.isTemplate && !!root.chosen
                    width: parent.width
                    text: root.chosen?.minPentad ? root.t("Requires Pentad {name} or newer", {
                        name: root.chosen.minPentad
                    }) : root.t("Minimum Pentad version not declared")
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: !!root.candidate && root.chosen?.kind === "widget"
                    width: parent.width
                    text: visible ? root.t("Version {version} · Widget API {api}", {
                        version: root.candidate.manifest.version,
                        api: root.candidate.manifest.apiVersion
                    }) : ""
                    font.weight: Font.Medium
                }
                PentadText {
                    visible: !!root.candidate && root.chosen?.kind === "widget"
                    width: parent.width
                    text: visible ? root.t("Placement: {name}", {
                        name: (root.candidate.manifest.pentads || root.candidate.manifest.allowedSlots || []).join(", ")
                    }) : ""
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: !!root.candidate && root.chosen?.kind === "widget" && !!root.candidate.manifest?.tool?.execution
                    width: parent.width
                    text: visible ? root.t("Declared execution: {name}", {
                        name: root.candidate.manifest.tool.execution
                    }) : ""
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                Repeater {
                    model: root.candidate && root.chosen?.kind === "widget" ? root.candidate.manifest.requires || [] : []
                    delegate: PentadText {
                        required property var modelData
                        width: sheet.width
                        text: modelData.command + " · " + root.t(root.candidate?.programs?.[modelData.command] === true ? "Available" : root.candidate?.programs?.[modelData.command] === false ? "Missing" : "Not checked") + (modelData.optional ? " · " + root.t("Optional") : " · " + root.t("Required")) + (modelData.package ? " · " + modelData.package : "")
                        color: Theme.tokens.textMuted
                        role: "caption"
                    }
                }
                PentadText {
                    visible: !!root.candidate && root.chosen?.kind === "widget" && (root.candidate.manifest?.requires || []).some(req => root.candidate?.programs?.[req.command] === false)
                    width: parent.width
                    text: root.t("Missing programs are not installed with this widget. Set them up separately in Widgets.")
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: !!root.themeDocument
                    width: parent.width
                    text: visible ? root.t("Theme format {name}", {
                        name: root.themeDocument.schemaVersion
                    }) : ""
                    font.weight: Font.Medium
                }
                Row {
                    visible: !!root.themeDocument?.theme
                    width: parent.width
                    spacing: Metrics.space2
                    Rectangle {
                        width: Metrics.controlLarge
                        height: width
                        radius: Metrics.radiusSmall
                        color: parent.visible ? root.themeDocument.theme.accent || Theme.tokens.accent : Theme.tokens.accent
                    }
                    PentadText {
                        text: parent.visible ? root.themeDocument.theme.accent || root.t("Current accent") : ""
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                Repeater {
                    model: root.themeDocument?.theme ? Object.keys(root.themeDocument.theme).filter(k => k !== "accent") : []
                    delegate: Row {
                        id: lookRow
                        required property string modelData
                        width: sheet.width
                        spacing: Metrics.space2
                        PentadText {
                            width: parent.width * 0.48
                            text: root.t(({
                                    appearance: "Appearance",
                                    palette: "Colors from",
                                    fontFamily: "Font",
                                    motionStyle: "Panel motion"
                                })[lookRow.modelData] || lookRow.modelData)
                            role: "caption"
                            color: Theme.tokens.textMuted
                        }
                        PentadText {
                            width: parent.width * 0.48
                            text: root.themeDocument?.theme?.[lookRow.modelData] || ""
                            color: Theme.tokens.text
                            role: "caption"
                        }
                    }
                }
                PentadText {
                    visible: !!root.themeDocument?.theme?.fontFamily && !Qt.fontFamilies().includes(root.themeDocument.theme.fontFamily)
                    width: parent.width
                    text: root.t("This font is not available. Your current font will be kept.")
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: root.isTemplate
                    width: parent.width
                    role: "caption"
                    text: root.t("Bundled settings only · no downloads, programs or elevated permissions")
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: root.isTemplate && root.chosen?.id === "pentad.private-presentation"
                    width: parent.width
                    text: root.t("Important and critical notifications follow your existing notification policy. Screen sharing detection depends on the running desktop.")
                    role: "caption"
                    color: Theme.tokens.textMuted
                }
                Repeater {
                    model: root.templatePreview ? root.templatePreview.changes : []
                    delegate: Row {
                        id: changeRow
                        required property var modelData
                        width: sheet.width
                        spacing: Metrics.space2
                        PentadText {
                            width: Math.max(0, parent.width - vals.width - Metrics.space2)
                            text: root.t(changeRow.modelData.label)
                        }
                        Column {
                            id: vals
                            width: Math.min(120, parent.width * 0.35)
                            PentadText {
                                width: parent.width
                                text: root.t("Before: {name}", {
                                    name: root.valueText(changeRow.modelData.before)
                                })
                                color: Theme.tokens.textMuted
                                role: "caption"
                            }
                            PentadText {
                                width: parent.width
                                text: root.t("After: {name}", {
                                    name: root.valueText(changeRow.modelData.after)
                                })
                                font.weight: Font.Medium
                            }
                        }
                    }
                }
                PentadText {
                    visible: root.isTemplate && root.recipes.notice !== ""
                    width: parent.width
                    text: root.recipeNotice(root.recipes.notice)
                    color: Theme.tokens.textMuted
                }
                Repeater {
                    model: !root.candidate ? [] : root.chosen.kind === "widget" ? (root.candidate.lines || []).filter(line => line.source !== "Program: {name}") : root.chosen.kind === "adapter" ? Adapters.permissionLines(root.candidate.permissions) : [
                        {
                            source: "Data only. No code or programs."
                        }
                    ]
                    delegate: PentadText {
                        required property var modelData
                        width: sheet.width
                        text: root.permissionText(modelData)
                    }
                }
                PentadText {
                    visible: !!root.current && !!root.current.local
                    width: parent.width
                    role: "caption"
                    text: root.t("A file you added or edited uses this name. It has been kept.")
                    color: Theme.tokens.textMuted
                }
                PentadText {
                    visible: root.catalog.problem !== "" || root.notice !== ""
                    width: parent.width
                    text: root.catalog.problem !== "" ? root.errorText(root.catalog.problem) : root.notice
                    color: root.catalog.problem !== "" ? Theme.tokens.error : Theme.tokens.textMuted
                }
                Flow {
                    width: parent.width
                    spacing: Metrics.space2
                    PentadButton {
                        objectName: "catalog-install"
                        visible: !root.isTemplate && !root.installedNow && (!root.current || Rules.entryState(root.chosen, root.catalog.installed) === "Update")
                        text: root.candidate ? root.current ? root.t("Update") : root.t("Install") : root.t("Review permissions")
                        variant: "primary"
                        pending: root.catalog.busy
                        requestedEnabled: !root.locked && !(root.current && root.current.local)
                        onClicked: root.candidate ? root.install() : root.inspect()
                    }
                    PentadButton {
                        objectName: "store-template-apply"
                        visible: root.isTemplate
                        variant: "primary"
                        text: root.templatePreview ? root.templatePreview.changed ? root.t("Apply template") : root.t("Already configured") : root.t("Review again")
                        pending: root.recipes.busy
                        requestedEnabled: !root.locked && (!root.templatePreview || root.templatePreview.changed)
                        onClicked: root.templatePreview ? root.recipes.apply(root.chosen.id, true) : root.recipes.review(root.chosen.id)
                    }
                    PentadButton {
                        objectName: "store-template-undo"
                        visible: root.isTemplate && !!root.recipes.lastUndo
                        text: root.t("Undo last template")
                        variant: "quiet"
                        requestedEnabled: !root.locked && !root.recipes.busy
                        onClicked: root.recipes.undo(true)
                    }
                    PentadButton {
                        objectName: "catalog-apply"
                        visible: root.chosen && root.chosen.kind === "theme" && !!root.current && !!root.current.document
                        text: root.t("Apply")
                        requestedEnabled: !root.locked && !root.catalog.pendingSave
                        onClicked: root.catalog.applyTheme(root.current.document)
                    }
                    PentadButton {
                        objectName: "catalog-theme-undo"
                        visible: root.chosen && root.chosen.kind === "theme" && !!root.catalog.undoLook
                        text: root.t("Undo")
                        variant: "quiet"
                        requestedEnabled: !root.locked && !root.catalog.pendingSave
                        onClicked: root.catalog.undo()
                    }
                    PentadButton {
                        objectName: "catalog-language"
                        visible: root.chosen && root.chosen.kind === "translation" && (root.installedNow || !!root.current)
                        text: root.t("Use this language")
                        requestedEnabled: !root.locked && !root.catalog.pendingSave
                        onClicked: root.catalog.switchLanguage(root.chosen.id)
                    }
                    PentadButton {
                        objectName: "catalog-add-to-bar"
                        visible: root.chosen && root.chosen.kind === "widget" && (root.installedNow || !!root.current)
                        text: root.t("Add to the bar")
                        requestedEnabled: !root.locked
                        onClicked: {
                            const settings = root.services.settings;
                            details.close();
                            settings.openPage("widgets");
                            settings.runAction("widgets.add");
                        }
                    }
                    PentadButton {
                        objectName: "catalog-remove"
                        visible: !!root.current && !root.current.local
                        text: root.t("Remove")
                        variant: "danger"
                        requestedEnabled: !root.locked && !root.catalog.busy
                        onClicked: root.catalog.remove(root.chosen, function (reply) {
                            if (reply.ok)
                                details.close();
                        })
                    }
                    PentadButton {
                        text: root.t("Close")
                        variant: "quiet"
                        onClicked: details.close()
                    }
                }
            }
        }
    }
}
