#include "copperhead_rdf/graph.hpp"
#include <ROOT/RDF/RDatasetSpec.hxx>
#include <ROOT/RDF/RSample.hxx>
#include <TFile.h>
#include <TTree.h>
#include <TROOT.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include <stdexcept>

namespace copperhead::rdf {
namespace {
template<class T> ROOT::RDF::RNode cast(ROOT::RDF::RNode n,const std::string &from,const std::string &to) {
 return n.Define(to,[](T x){return static_cast<double>(x);},{from});
}
ROOT::RDF::RNode scalar(ROOT::RDF::RNode n,const std::string &from,const std::string &to) {
 const auto t=n.GetColumnType(from);
 if(t=="double"||t=="Double_t") return cast<double>(n,from,to);
 if(t=="float"||t=="Float_t") return cast<float>(n,from,to);
 if(t=="int"||t=="Int_t") return cast<int>(n,from,to);
 if(t=="unsigned int"||t=="UInt_t") return cast<unsigned>(n,from,to);
 if(t=="long"||t=="Long_t") return cast<long>(n,from,to);
 if(t=="unsigned long"||t=="ULong_t") return cast<unsigned long>(n,from,to);
 if(t=="Long64_t"||t=="long long") return cast<long long>(n,from,to);
 if(t=="ULong64_t"||t=="unsigned long long") return cast<unsigned long long>(n,from,to);
 if(t=="bool"||t=="Bool_t") return cast<bool>(n,from,to);
 throw std::invalid_argument("Unsupported scalar type for "+from+": "+t);
}
}
ROOT::RDF::RNode make_source(const std::string &file,const std::string &tree,std::int64_t begin,std::int64_t end) {
 if(begin<0||end<=begin) throw std::invalid_argument("Invalid entry interval");
 ROOT::RDF::Experimental::RDatasetSpec spec;
 spec.AddSample({"partition",tree,file});
 spec.WithGlobalRange({begin,end});
 return ROOT::RDF::RNode(ROOT::RDataFrame(std::move(spec)));
}
void validate_file(const std::string &file,const std::string &tree,std::int64_t entries,const std::string &uuid) {
 std::unique_ptr<TFile> input(TFile::Open(file.c_str(),"READ"));
 if(!input||input->IsZombie()) throw std::runtime_error("Cannot open "+file);
 auto *t=input->Get<TTree>(tree.c_str());
 if(!t||t->GetEntries()!=entries) throw std::runtime_error("Stale entry metadata: "+file);
 if(!uuid.empty()&&uuid!=input->GetUUID().AsString()) throw std::runtime_error("Stale UUID: "+file);
}
ROOT::RDF::RNode select_skim(ROOT::RDF::RNode n,const Selection &s,const std::vector<std::string> &cols) {
 // columns: mass, njets, nbloose, nbmedium, mjj, deta, pt1, eta1, eta2,
 //          fatjets, MET. Python resolves variation suffixes, C++ evaluates cuts.
 if(cols.size()!=11) throw std::invalid_argument("Selection requires eleven resolved columns");
 mass_region(125,s.region); eta_region(2,0,0,s.eta_region); // validate even for empty sources
 if(s.category!="nocat"&&s.category!="bJetVeto"&&s.category!="vbf"&&s.category!="ggh")
   throw std::invalid_argument("Unknown category "+s.category);
 for(unsigned i=0;i<cols.size();++i) {
   const auto name="__ch_sel_"+std::to_string(i);
   if(cols[i].empty()) n=n.Define(name,[]{return 0.;});
   else n=scalar(n,cols[i],name);
 }
 n=n.Filter([r=s.region](double m){return mass_region(m,r);},{"__ch_sel_0"},"mass_region");
 if(s.category!="nocat")
   n=n.Filter([vh=s.vh_veto](double nj,double l,double m,double f,double met){return production_veto(nj,l,m,vh,f,met);},
     {"__ch_sel_1","__ch_sel_2","__ch_sel_3","__ch_sel_9","__ch_sel_10"},"production_veto");
 if(s.category=="vbf"||s.category=="ggh")
   n=n.Filter([want=s.category=="vbf"](double m,double d,double p){return vbf_tag(m,d,p)==want;},
    {"__ch_sel_4","__ch_sel_5","__ch_sel_6"},"production_category");
 return n.Filter([r=s.eta_region](double nj,double a,double b){return eta_region(nj,a,b,r);},
   {"__ch_sel_1","__ch_sel_7","__ch_sel_8"},"jet_eta_region");
}
Histogram histogram(ROOT::RDF::RNode n,const std::string &value,const std::string &weight,const std::vector<double> &edges) {
 if(edges.size()<2||!std::all_of(edges.begin(),edges.end(),[](double x){return std::isfinite(x);})||
   std::adjacent_find(edges.begin(),edges.end(),std::greater_equal<double>())!=edges.end())
   throw std::invalid_argument("Histogram edges must be finite and strictly increasing");
 n=scalar(n,value,"__ch_hist_value"); n=scalar(n,weight,"__ch_hist_weight");
 auto count=n.Count();
 auto h=n.Histo1D<double,double>({"partition","",static_cast<int>(edges.size()-1),edges.data()},"__ch_hist_value","__ch_hist_weight");
 Histogram out; out.edges=edges; out.count=*count;
 for(int b=1;b<=h->GetNbinsX();++b) {out.sumw.push_back(h->GetBinContent(b)); out.sumw2.push_back(std::pow(h->GetBinError(b),2));}
 out.underflow=h->GetBinContent(0); out.overflow=h->GetBinContent(h->GetNbinsX()+1);
 out.underflow2=std::pow(h->GetBinError(0),2); out.overflow2=std::pow(h->GetBinError(h->GetNbinsX()+1),2);
 return out;
}
void snapshot(ROOT::RDF::RNode n,const std::string &path,const std::vector<std::string> &columns) {
 ROOT::RDF::RSnapshotOptions options; options.fMode="RECREATE";
 n.Snapshot("Events",path,columns,options);
}
std::string root_version() {return gROOT->GetVersion();}
}
