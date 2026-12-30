import QtQuick 2.12

// One picture of the large animations: name without .png. Each set of colours has its own drawings
Image { property string pic: ""; source: pic !== "" ? "anim/" + T.set + "/" + pic + ".png" : ""; smooth: true; mipmap: true }
