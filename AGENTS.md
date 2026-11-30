# AGENTS.md

Guidelines and conventions for AI coding agents working in this repository.

## Project Structure

- `apps/mobile`: Expo + TypeScript mobile client
- `apps/dashboard`: React + MapLibre + Three.js visualization dashboard
- `backend/`: FastAPI backend, WebSocket streams, models, and services
- `agents/`: LangGraph multi-agent orchestration (`goal`, `route`, `context`, `memory`)
- `perception/`: Detectors, tracking, lane detection, and evaluation
- `planning/`: Global route, behavior planner, local trajectory, and safety rules
- `simulation/`: CARLA client, sensors, controllers, scenarios, and SUMO integration
- `maps/`: OSM, OpenDRIVE, and map configurations
- `data/`: Traffic, weather, and training datasets
