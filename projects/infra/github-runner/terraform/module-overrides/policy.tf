resource "azurerm_linux_virtual_machine_scale_set" "this" {
  lifecycle {
    # Azure Policy maintains the monitoring extensions, identity and these two tags.
    ignore_changes = [
      extension,
      identity,
      tags["azsecpack"],
      tags["platformsettings.host_environment.service.platform_optedin_for_rootcerts"],
      rolling_upgrade_policy,
    ]
  }
}

resource "azurerm_network_security_group" "runners" {
  lifecycle {
    # Replacing the inline rule collection would delete the live NRMS rules.
    ignore_changes = [security_rule]
  }
}

resource "azurerm_subnet_network_security_group_association" "runners" {
  lifecycle {
    ignore_changes = [network_security_group_id]
  }
}

resource "azurerm_public_ip" "bastion" {
  lifecycle {
    ignore_changes = [
      tags["hybrid-vm-migration-publicip-mustbefirstpartytagged-skip-flag"],
      tags["hybrid-vm-migration-publicip-mustbefirstpartytagged-skip-justification"],
    ]
  }
}
