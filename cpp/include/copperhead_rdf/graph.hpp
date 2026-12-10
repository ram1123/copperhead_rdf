#pragma once
#include "copperhead_rdf/physics.hpp"
#include <ROOT/RDataFrame.hxx>
#include <cstdint>
#include <string>
#include <vector>
namespace copperhead::rdf {
struct Selection {
  std::string region="h-peak", category="vbf", eta_region="all";
  bool vh_veto=false;
};
struct Histogram {
  std::vector<double> edges, sumw, sumw2;
  std::uint64_t count=0;
  double underflow=0, overflow=0, underflow2=0, overflow2=0;
};
// All Define/Filter/action templates are instantiated in the shared library.
ROOT::RDF::RNode make_source(const std::string &file, const std::string &tree,
  std::int64_t begin, std::int64_t end);
ROOT::RDF::RNode select_skim(ROOT::RDF::RNode node, const Selection &selection,
  const std::vector<std::string> &columns);
Histogram histogram(ROOT::RDF::RNode node, const std::string &value,
  const std::string &weight, const std::vector<double> &edges);
void snapshot(ROOT::RDF::RNode node, const std::string &path,
  const std::vector<std::string> &columns);
void validate_file(const std::string &file,const std::string &tree,
  std::int64_t entries,const std::string &uuid);
std::string root_version();
}
