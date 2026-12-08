// Dump full TPC waveforms of one event from decoded ICARUS RawDigits for event displays.
// Usage: dump_event <output.root> <event number> <raw|filtered> <input files...>
#include "gallery/Event.h"
#include "gallery/Handle.h"
#include "canvas/Utilities/InputTag.h"
#include "lardataobj/RawData/RawDigit.h"
#include "lardataobj/RawData/raw.h"

#include "TFile.h"
#include "TTree.h"

#include <iostream>
#include <string>
#include <vector>

int main(int argc, char** argv)
{
  if (argc < 5) {
    std::cerr << "Usage: " << argv[0] << " <output.root> <event> <raw|filtered> <input files...>\n";
    return 1;
  }
  int const wanted = std::stoi(argv[2]);
  std::string const suffix = std::string(argv[3]) == "raw" ? "RAW" : "";
  std::vector<std::string> files(argv + 4, argv + argc);

  const std::vector<std::string> tpcs = {"EE", "EW", "WE", "WW"};

  TFile out(argv[1], "RECREATE");
  TTree tree("wf", "Waveforms of one event");
  int event, tpc, channel;
  std::vector<short> adc;
  tree.Branch("event", &event);
  tree.Branch("tpc", &tpc);
  tree.Branch("channel", &channel);
  tree.Branch("adc", &adc);

  bool found = false;
  for (gallery::Event ev(files); !ev.atEnd(); ev.next()) {
    event = ev.eventAuxiliary().event();
    if (event != wanted) continue;
    found = true;
    for (int t = 0; t < (int)tpcs.size(); ++t) {
      art::InputTag tag("daqTPCROI", "PHYSCRATEDATATPC" + tpcs[t] + suffix);
      gallery::Handle<std::vector<raw::RawDigit>> h;
      if (!ev.getByLabel(tag, h)) {
        std::cerr << "Missing " << tag << "\n";
        continue;
      }
      tpc = t;
      for (auto const& d : *h) {
        adc.resize(d.Samples());
        raw::Uncompress(d.ADCs(), adc, d.GetPedestal(), d.Compression());
        channel = d.Channel();
        tree.Fill();
      }
    }
    break;
  }
  if (!found) {
    std::cerr << "Event " << wanted << " not found\n";
    return 1;
  }
  out.Write();
  return 0;
}
