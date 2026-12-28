pragma ComponentBehavior: Bound
import QtQml
import "../logic/spotlight-contributions.mjs" as Contributions

QtObject {
    id: root
    required property var host
    required property var services
    readonly property var registry: services.plugins?.extensions || null
    readonly property bool active: host.visible && !host.pending && !host.choosingWindowsFor
        && !services.safeMode && !services.preview
    readonly property string targetId: host.selectedResult?.id || ''
    readonly property int policyRevision: registry?.revision ?? 0
    property int selectionEpoch: 0
    onTargetIdChanged: ++selectionEpoch
    property var sent: null
    onRegistryChanged: { ++selectionEpoch; sent = null; }
    onPolicyRevisionChanged: ++selectionEpoch
    onActiveChanged: { ++selectionEpoch; if (!active) sent = null; }

    function rowsFor(result) {
        // Registry increments revision on grant, revoke, availability and manifest changes.
        return Contributions.rowsFor(result, { active, profileEnabled: host.launchProfilesEnabled,
            profileRevision: host.launchLinks?.routes?.revision, registry, registryEpoch: policyRevision, token: host.session.token(),
            text: source => services.text(source) });
    }
    function arm(offered, at, selectOnPress) {
        if (!active || !['results', 'actions'].includes(host.page) || !offered || !Number.isInteger(at)) return null;
        const row = rowsFor(host.results[at]).find(item => Contributions.sameOffer(item, offered));
        if (!row || (!selectOnPress && at !== host.selectedIndex)) return null;
        if (selectOnPress) host.selectedIndex = at;
        return { row, at, selection: selectionEpoch, registry: row.ownerId ? registry : null };
    }
    function invoke(receipt) {
        if (!receipt || !active || !['results', 'actions'].includes(host.page) || receipt.at !== host.selectedIndex
                || receipt.selection !== selectionEpoch) return false;
        const result = host.selectedResult;
        const row = rowsFor(result).find(item => Contributions.sameOffer(item, receipt.row));
        if (!row) return false;
        if (!row.ownerId) return row.id === 'launch-profiles' && host.showLaunchProfiles();
        const context = Contributions.contextFor(row, result);
        if (!context || receipt.registry !== registry) return false;
        if (!registry.invokeAction(row.ownerId, row.actionId, context, row.revision)) {
            host.error = services.text('Action unavailable. Reopen the actions menu.');
            return false;
        }
        sent = { row, selection: selectionEpoch, token: host.session.token() };
        host.page = 'results';
        host.error = '';
        host.status = services.text('Sent to {extension}', { extension: row.ownerName });
        return true;
    }
    function choose(row) { return invoke(arm(row, host.selectedIndex, false)); }
    function enterKey(modifiers, repeat) {
        if (host.page === 'actions') {
            if (!repeat && modifiers === Qt.NoModifier) host.chooseMenuAction(host.actions[host.actionIndex]);
            return true;
        }
        if (host.page !== 'results') return false;
        if (repeat) return true;
        if (modifiers !== (Qt.ControlModifier | Qt.ShiftModifier)) return false;
        const row = rowsFor(host.selectedResult).find(item => item.shortcut === 'Ctrl+Shift+Enter');
        if (row) choose(row);
        // The reserved chord is inert when unavailable, not a normal Enter or a new window.
        return true;
    }

    property Connections completion: Connections {
        target: root.registry
        ignoreUnknownSignals: true
        function onActionFinished(ownerId, actionId, ok, reason) {
            const sent = root.sent;
            if (!sent || sent.row.ownerId !== ownerId || sent.row.actionId !== actionId) return;
            root.sent = null;
            if (!root.active || root.host.page !== 'results' || !root.host.session.current(sent.token)
                    || sent.selection !== root.selectionEpoch) return;
            root.host.status = ok ? root.services.text('Completed: {extension}', { extension: sent.row.ownerName }) : '';
            root.host.error = ok ? '' : root.services.text('Action failed: {extension}', { extension: sent.row.ownerName });
        }
    }
}
