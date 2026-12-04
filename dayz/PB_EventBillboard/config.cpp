// PB_EventBillboard - double-sided event billboard for DayZ (Project Blackout)
// Poster 8 x 4.5 m on both sides, lower edge 3 m above ground, total height approx. 8.1 m.
// The model origin is on the ground, in the middle between the two legs.
// The front poster faces +z (north at yaw 0); the back poster faces the other way.

class CfgPatches
{
	class PB_EventBillboard
	{
		units[] = {"PB_Billboard_DavidsDeathmatch"};
		weapons[] = {};
		requiredVersion = 0.1;
		requiredAddons[] = {"DZ_Data"};
	};
};

class CfgVehicles
{
	class HouseNoDestruct;

	// Base class. Every event gets its own class below with its own poster textures.
	class PB_Billboard_Base: HouseNoDestruct
	{
		scope = 1;
		displayName = "Event Billboard";
		model = "PB_EventBillboard\data\pb_billboard.p3d";
		hiddenSelections[] = {"poster_front", "poster_back"};
	};

	// David's Deathmatch (provided by Void)
	class PB_Billboard_DavidsDeathmatch: PB_Billboard_Base
	{
		scope = 2;
		displayName = "Billboard - David's Deathmatch";
		hiddenSelectionsTextures[] =
		{
			"PB_EventBillboard\data\dd_poster_co.paa",	// poster_front
			"PB_EventBillboard\data\dd_poster_co.paa"	// poster_back
		};
	};

	// Template for the next event: copy the class, rename it, point it at the new
	// poster (2048 x 1024 *_co.paa in PB_EventBillboard\data) and add it to units[] above.
	//
	// class PB_Billboard_NextEvent: PB_Billboard_Base
	// {
	// 	scope = 2;
	// 	displayName = "Billboard - Next Event";
	// 	hiddenSelectionsTextures[] =
	// 	{
	// 		"PB_EventBillboard\data\next_event_co.paa",
	// 		"PB_EventBillboard\data\next_event_co.paa"
	// 	};
	// };
};
