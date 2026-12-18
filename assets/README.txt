Drop model files here. Nothing in this folder is distributed with Axis.

demo.py looks for assets/engine.glb. Fetch it with:

    python demo.py --download --dry-run

It is the "2 Cylinder Engine" sample from the archived Khronos repository
https://github.com/KhronosGroup/glTF-Sample-Models/tree/main/2.0/2CylinderEngine
(data conversion from the original JT to COLLADA by Okino Computer Graphics).
That repository states no explicit licence for the model; check the terms
before publishing renders of it.

Without the file, demo.py renders a procedural stand-in engine with the same
part names (Block, CylinderHead, Camshaft, Crankshaft, Flywheel, Piston_1..4).
