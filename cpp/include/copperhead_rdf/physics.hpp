#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace copperhead::rdf {
struct P4 { double pt, eta, phi, mass; };
struct Pair { P4 p4; double rapidity; };
double delta_phi(double a, double b);
double delta_r(const P4 &a, const P4 &b);
Pair sum(const P4 &a, const P4 &b);
double rounded_eta(double eta);
bool mass_region(double mass, const std::string &region);
bool eta_region(int njets, double eta1, double eta2, const std::string &region);
bool production_veto(int njets, int loose, int medium, bool vh, int fatjets, double met);
bool vbf_tag(double mass, double deta, double pt);
double product(const std::vector<double> &components);
// Recompute replacement products without nominal division (zero weights are valid).
double replace_weight(const std::vector<double> &components, unsigned index, double shifted);
struct MuonCuts { double pt = 20., eta = 2.4, iso = .25; };
std::vector<unsigned> select_muons(const std::vector<P4> &muons,
  const std::vector<double> &iso, const std::vector<bool> &id,
  const std::vector<bool> &global, const std::vector<bool> &tracker, const MuonCuts &cuts);
}
