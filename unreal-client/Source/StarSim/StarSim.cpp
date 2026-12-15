#include "StarSim.h"
#include "StarSimNative.h"

void FStarSimModule::StartupModule()
{
	FStarSimNative::Load();
}

void FStarSimModule::ShutdownModule()
{
	FStarSimNative::Unload();
}

IMPLEMENT_PRIMARY_GAME_MODULE(FStarSimModule, StarSim, "StarSim");
