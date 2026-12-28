import QtQuick
import QtQml
import qs.theme
import qs.features.settings

Rectangle {
    id: scene
    width: 400
    height: 750
    color: Theme.tokens.surface
    property int exports: 0
    property int imports: 0
    property int applies: 0
    property int undos: 0
    property var mock: QtObject {
        property bool ready: true
        property bool busy: false
        property string ioStep: ""
        property var savedPath: ""
        property var chosen: null
        property var lastUndo: null
        property var chosenSummary: null
        property var receipt: null
        property string error: ""
        function saveExport() { scene.exports++; savedPath = "~/pentad-desktop-example.json"; }
        function chooseImport() {
            scene.imports++;
            chosen = ({});
            chosenSummary = ({ name: "Field Notes", theme: {appearance:"light",accent:"#A8895A",motionStyle:"smooth"},
                layout:{clockFormat:"24h",clockSize:18,workspaceCount:5},barEdge:"top",barHeight:36,
                zones:{left:[{moduleId:"pentad.telemetry"}],center:[{moduleId:"pentad.activity"}],
                    right:[{moduleId:"pentad.clock"}],"right-menu":[{moduleId:"pentad.clock",size:"row"},{moduleId:"pentad.weather"}]},skippedFont:"" });
        }
        function cancelImport() { chosen = null; chosenSummary = null; }
        function applyChosen() { scene.applies++; cancelImport(); lastUndo = ({}); receipt = ({ok:true,reason:"applied"}); }
        function undo(confirmed) { if (confirmed) { scene.undos++; lastUndo = null; receipt = ({ok:true,reason:"undone"}); } return {ok:true}; }
    }
    property var services: QtObject {
        property var desktopSetup: scene.mock
        property var plugins: ({ catalog: {
            "pentad.telemetry": {manifest:{name:"Telemetry"}}, "pentad.activity":{manifest:{name:"Live island"}},
            "pentad.clock":{manifest:{name:"Clock"}}, "pentad.weather":{manifest:{name:"Weather"}}
        }})
        function text(source,args) {
            for(const k of Object.keys(args||{})) source = source.replace("{"+k+"}",args[k]);
            return source;
        }
    }

    SettingsDesktopShare {
        id: card
        objectName: "desktop-card"
        x: 16
        y: 16
        width: scene.width - 32
        height: implicitHeight
        services: scene.services
    }
}
