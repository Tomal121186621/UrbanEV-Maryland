package se.urbanEV.stats;

import com.google.inject.Inject;
import org.matsim.api.core.v01.Id;
import org.matsim.api.core.v01.events.VehicleEntersTrafficEvent;
import org.matsim.api.core.v01.events.handler.VehicleEntersTrafficEventHandler;
import org.matsim.contrib.ev.MobsimScopeEventHandler;
import se.urbanEV.MobsimScopeEventHandling;
import se.urbanEV.fleet.ElectricFleet;
import se.urbanEV.fleet.ElectricVehicle;

import java.util.HashSet;
import java.util.Set;

/**
 * Periodic boundary condition for the battery state (Maryland study, 2026-12).
 *
 * The simulated days repeat the same daily travel, so in a steady state each vehicle should leave home on the first
 * day with the charge it has when it leaves home on the second day. When the JVM is started with
 * -DsocCarryOver=true, this handler records every vehicle's own state of charge at its first departure at or after
 * hour -DsocCarryOverHour (default 24, the start of the second simulated day), and
 * {@link MobsimScopeEventHandling} uses it as that vehicle's initial charge in the next iteration. A vehicle that
 * does not drive after that hour keeps its initial charge. Without the flag nothing changes.
 */
public class SocCarryOverListener implements VehicleEntersTrafficEventHandler, MobsimScopeEventHandler {
	public static final boolean ENABLED = Boolean.parseBoolean(System.getProperty("socCarryOver", "false"));
	public static final double CARRY_TIME = 3600.0 * Double.parseDouble(System.getProperty("socCarryOverHour", "24"));

	private final ElectricFleet fleet;
	private final MobsimScopeEventHandling handling;
	private final Set<Id<ElectricVehicle>> recorded = new HashSet<>();

	@Inject
	public SocCarryOverListener(ElectricFleet fleet, MobsimScopeEventHandling handling) {
		this.fleet = fleet;
		this.handling = handling;
		handling.addMobsimScopeHandler(this);
	}

	@Override
	public void handleEvent(VehicleEntersTrafficEvent event) {
		if (event.getTime() < CARRY_TIME) return;
		Id<ElectricVehicle> id = Id.create(event.getVehicleId(), ElectricVehicle.class);
		if (!recorded.add(id)) return;
		ElectricVehicle ev = fleet.getElectricVehicles().get(id);
		if (ev != null) handling.recordCarrySoc(id, ev.getBattery().getSoc());
	}
}
