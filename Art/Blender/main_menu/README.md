# Main Menu Campfire Scene (sc-main-menu)

Blender source assets, export scripts, Unity URP assets, and verification renders for the 4-party campfire main menu scene.

## Repository Layout

- `Assets/SleepingCalamity/` — Unity URP scene (`Scenes/MainMenuCampfire.unity`), custom character/fire shader (`Shaders/SleepingCalamityCharacterLit.shader`), runtime idle/blink/flicker scripts (`Scripts/`), editor scene builder (`Editor/BuildCampfireMenuScene.cs`), FBX models (`Models/`), extracted PBR textures (`Textures/`), materials (`Materials/`), and animator controllers (`Animations/`).
- `Art/Blender/main_menu/Models/` — Source `.glb` characters, 4K heads, weapons, and environment meshes.
- `Art/Blender/main_menu/Scripts/` — Blender `5.2.2 LTS` pipeline (`build_and_export_all.py`, `extract_pbr_maps.py`).
- `Reference/main_menu/` — Final firelit, motion, neutral-light, and blink verification captures.

## Rebuilding

- **Unity:** Open the scene `Assets/SleepingCalamity/Scenes/MainMenuCampfire.unity` or run **Sleeping Calamity > Build Main Menu Campfire Scene** (`BuildCampfireMenuScene.Build`).
- **Blender:** Run `Art/Blender/main_menu/Scripts/build_and_export_all.py` in Blender to regenerate and export the campfire FBXs directly into `Assets/SleepingCalamity/Models/`.
