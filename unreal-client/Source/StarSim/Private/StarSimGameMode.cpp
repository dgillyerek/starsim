#include "StarSimGameMode.h"
#include "StarSimCameraPawn.h"
#include "StarSimHUD.h"
#include "StarSimPlayerController.h"

AStarSimGameMode::AStarSimGameMode()
{
	DefaultPawnClass = AStarSimCameraPawn::StaticClass();
	PlayerControllerClass = AStarSimPlayerController::StaticClass();
	HUDClass = AStarSimHUD::StaticClass();
}
