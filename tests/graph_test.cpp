// Synthetic ROOT regression: interval boundaries, float/int input conversion,
// signed weights, sumw2, category migration, and serial/IMT execution.
#include "copperhead_rdf/graph.hpp"
#include <TFile.h>
#include <TTree.h>
#include <filesystem>
#include <stdexcept>
#include <unistd.h>
using namespace copperhead::rdf;
void check(bool ok) {if(!ok) throw std::runtime_error("RDF graph contract failed");}
int main(int argc,char **argv) {
  unsigned threads=argc>1 ? std::stoul(argv[1]) : 1;
  if(threads>1) ROOT::EnableImplicitMT(threads);
  else ROOT::DisableImplicitMT();
  const auto path=(std::filesystem::temp_directory_path()/
    ("copperhead-rdf-fixture-"+std::to_string(getpid())+".root")).string();
  std::string uuid;
  {
    TFile file(path.c_str(),"RECREATE");
    TTree tree("Events","synthetic scalar skim");
    float mass, mjj=500, deta=3, pt=40, eta1=1, eta2=-2;
    int njets=2,loose=0,medium=0;
    double weight;
    tree.Branch("dimuon_mass",&mass);
    tree.Branch("jj_mass_nominal",&mjj);
    tree.Branch("jj_dEta_nominal",&deta);
    tree.Branch("jet1_pt_nominal",&pt);
    tree.Branch("jet1_eta_nominal",&eta1);
    tree.Branch("jet2_eta_nominal",&eta2);
    tree.Branch("njets_nominal",&njets);
    tree.Branch("nBtagLoose_nominal",&loose);
    tree.Branch("nBtagMedium_nominal",&medium);
    tree.Branch("wgt_nominal",&weight);
    const float masses[]={115,135,134.9,110,150,125,125,125};
    for(int i=0;i<8;++i) {
      mass=masses[i]; weight=(i%2 ? -1. : 1.)*(i+1);
      loose=i==5 ? 2 : 0; deta=i==6 ? 2.5 : 3.; pt=i==7 ? 35 : 40;
      tree.Fill();
    }
    tree.Write(); uuid=file.GetUUID().AsString();
  }
  validate_file(path,"Events",8,uuid);
  bool stale=false;
  try {validate_file(path,"Events",9,uuid);} catch(const std::runtime_error &) {stale=true;}
  check(stale);
  Selection selection; selection.region="signal";
  const std::vector<std::string> columns={"dimuon_mass","njets_nominal","nBtagLoose_nominal",
    "nBtagMedium_nominal","jj_mass_nominal","jj_dEta_nominal","jet1_pt_nominal",
    "jet1_eta_nominal","jet2_eta_nominal","",""};
  auto full=select_skim(make_source(path,"Events",0,8),selection,columns);
  auto h=histogram(full,"dimuon_mass","wgt_nominal",{110,115,135,150});
  check(h.count==4&&h.sumw==std::vector<double>({-4,4,-2}));
  for(unsigned i=0;i<3;++i) check(std::abs(h.sumw2[i]-std::vector<double>({16,10,4})[i])<1.e-10);
  auto slice=select_skim(make_source(path,"Events",1,4),selection,columns);
  auto hs=histogram(slice,"dimuon_mass","wgt_nominal",{110,115,135,150});
  check(hs.count==3&&hs.sumw==std::vector<double>({-4,3,-2}));
  std::filesystem::remove(path);
}
