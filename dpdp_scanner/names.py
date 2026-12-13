"""Common Indian first names and surnames (Roman and Devanagari).

Used to find person names that have no "Name:" label or honorific. A match
needs a known first name followed by a known surname (or two known first
names), so ordinary capitalised phrases are not flagged. Lists are small
and editable; add local names here.
"""
from __future__ import annotations

FIRST_NAMES = set("""
aarav aarti aaryan abha abhay abhijeet abhijit abhinav abhishek aditi aditya ajay ajit akash akhil
akshay alka alok aman amar amarjeet amit amita amitabh amol amrita amrit anand anant anika anil anita
anjali anju ankit ankita ankur anmol annu anoop anshu anuj anupam anuradha anurag anushka anwar aparna
archana arjun arpita arti arun aruna arvind asha ashish ashok ashwin asif asma atul avinash ayesha ayush
babita babli babu babulal badal balram balwant bharat bhagwan bhagwati bhanu bharti bhavna bhavesh
bhupendra bhupesh bimla bindu binod bipin brijesh chaman champa chanchal chandan chandra chandrakant
chandrashekhar chetan chhaya chhotu chitra deepa deepak deepika deepti devendra dev devi dhananjay
dharmendra dharmesh dhruv dilip dinesh dipak dipika divya durga dushyant farhan farida fatima gaurav
gauri gayatri geeta geetanjali girish gita gopal govind gulshan gunjan gurpreet hari harish harsh harsha
harshit hemant hema hemlata himanshu hira imran indira indu irfan ishaan ishita jagdish jai jaya jayant
jaishree jitendra jyoti kailash kajal kalpana kamal kamala kamla kamlesh kanchan kapil karan karishma
kavita kavya keshav ketan khushboo kiran kishan kishore komal krishna kuldeep kumari kunal lakshmi
lalit lalita lata laxmi leela lokesh madhu madhuri mahendra mahesh mamta manish manisha manju manoj
mansi meena meera megha mehul mohan mohammad mohammed mohd mohit monika mukesh mukul munna nagendra
naina namita nandini narayan narendra naresh naveen navneet neelam neeraj neetu neha nidhi nikhil
nikita nilesh nirmala nisha nitin nitesh omprakash pallavi pankaj paras parveen pawan payal pooja
poonam pradeep prakash pramod pranav prashant pratibha pratik praveen prem prerna prince priya priyanka
puja punam pushpa rachna radha radhika raghav rahul raj rajan rajat rajendra rajesh rajeev rajiv
rajkumar rajni rakesh rakhi ram ramesh rameshwar ramesh rani ranjana ranjeet ranjit rashmi ravi ravindra
rekha renu reshma ritu rohan rohit roshan ruchi rupa rupesh sachin sadhana sagar sahil sakshi salma
sameer samir sandeep sandhya sangeeta sanjay sanjeev sanju santosh sapna sarita saroj satish satya
savita seema shabnam shailesh shakti shalini shankar shanti sharad sharda shashi sheela shikha shilpa
shiv shivam shobha shreya shruti shubham shweta siddharth sneha sonal sonam sonia sonu suman sumit
sunil sunita suraj surendra suresh sushil sushma swati tanvi tanuja tarun tejas uma umesh urmila usha
uttam vandana varsha varun vasant vibha vidya vijay vijaya vikas vikram vimal vinay vineet vinita vinod
vipin vishal vishnu vivek yash yashoda yogesh yogendra zaid zainab zoya abdul ahmed akbar ali aslam
iqbal javed kareem karim nasreen rahim rashid rizwan sabina salim saleem shahid shahnaz shakeel sultana
tabassum yusuf gurdeep gurmeet harjeet harpreet jaspreet jasbir kuldip manpreet navjot paramjit
simran sukhwinder balwinder jagjit inderjit rupinder hardeep ganesh murugan lakshman senthil selvi
anbu arumugam karthik kavitha latha mani muthu padma prabhu raja ramya revathi saravanan shanmugam
sivakumar subramanian sundar suresh thangam venkatesh vijayalakshmi anitha bhuvana divakar gopi
nagaraj raghu ramu satyanarayana srinivas sridhar sujatha swapna vasudha venkat appa bapu dada
kashi bhola sukhdev ramdas ramprasad shyam ghanshyam radheshyam rambabu ramkumar ramlal shivkumar
jagannath jagat jamuna janaki kaushalya kusum maya parvati phoolwati premlata pushplata rajkumari
ramkali ramvati sarla sarojini savitri shakuntala sharmila shashikala sudha sulochana sumitra
sunanda tulsi urvashi vimla
""".split())

SURNAMES = set("""
agarwal aggarwal agrawal ahirwar ahuja ali ansari arora bajaj bansal banerjee bhardwaj bhatia bhatt
bhati bhosale bose chandel chandra chaudhary chaudhari chauhan chawla chopra choudhary das dash desai
deshmukh deshpande devi dixit dubey dutta gandhi garg gautam ghosh gill goel gowda goyal gupta iyer
jadhav jain jaiswal jangid jha joshi kadam kamble kapoor kashyap kaur khan khanna kohli kulkarni kumar
kumari kushwaha lal mahato maheshwari malhotra malik mandal mehta mehra meena menon mishra mittal
mohanty mondal more mukherjee nair naik nath negi pandey pandit panwar parmar patel pathak patil pawar
prajapati prasad qureshi rai raj rajput rana rao rathore rathod rawat reddy roy sahu saini saxena
sen seth shah shaikh sharma shinde shukla siddiqui singh sinha solanki soni srivastava sethi suthar
tiwari tomar tripathi trivedi tyagi upadhyay varma verma vishwakarma yadav bai bano begum khatun
lodhi lodhi kushwah dhakad rajak baghel bhil gond oraon munda soren hansda tudu murmu marandi kisku
mahto paswan manjhi ram chamar jatav valmiki kori kol saket sahni nishad mallah kewat dhimar
pillai nadar naidu chettiar gounder mudaliar shetty hegde kamath pai bhat menon kurup namboodiri
thakur thakkar vaghela jadeja zala chavda makwana vasava gamit chaudhri dangi meghwal bairwa
khatik mali sain nai teli kumhar lohar sonkar dhobi vaishya baniya marwari bishnoi jat gurjar
gujjar ahir sengar bundela sisodia chandravanshi bhadoria kachhi kushwaha sharma pandya vyas
dave nagar bhargava sood bedi sandhu sidhu grewal dhillon brar bajwa randhawa cheema
""".split())

FIRST_NAMES_HI = set("""
अमित अनिल अनीता अनिता अंजलि अर्चना अरुण अशोक आशा आरती आकाश अजय अभिषेक अभिजीत आदित्य
बबिता भारती भगवान बिमला चंदा चंद्र चंपा दीपक दीपा दिनेश दिव्या दुर्गा गणेश गीता गोपाल
गोविंद हरि हरीश हेमलता इंदिरा इंदु जगदीश जय ज्योति कमल कमला कमलेश कल्पना कविता
किरण कृष्ण कृष्णा लक्ष्मी लता ललिता महेश महेंद्र ममता मनीष मनोज मंजू मीना मीरा मोहन मुकेश
नरेश नरेंद्र नीलम नीतू नेहा निर्मला निशा ओमप्रकाश पंकज पवन पूजा पूनम प्रदीप प्रकाश प्रमोद
प्रिया प्रियंका पुष्पा राधा राजेश राजेंद्र राजू राकेश राम रमेश रामेश्वर रानी रंजना रश्मि रवि
रेखा रेणु रितु रोहित सचिन संदीप संध्या संगीता संजय संजीव संतोष सरिता सरोज सतीश सविता
सीमा शंकर शांति शारदा शशि शीला शिव श्याम श्वेता सोनू सुमन सुनील सुनीता सुरेंद्र सुरेश सुशीला
सुषमा उमा उमेश उषा वंदना विजय विकास विनोद विष्णु विवेक योगेश यशोदा कुसुम माया पार्वती
सावित्री शकुंतला सुधा तुलसी विमला फूलवती रामकली रामवती घनश्याम राधेश्याम रामबाबू रामलाल
शिवकुमार जानकी कौशल्या सुमित्रा मुन्ना छोटू बबलू पप्पू गुड्डू मोहम्मद अब्दुल सलमा फातिमा
""".split())

SURNAMES_HI = set("""
अग्रवाल अहिरवार बघेल भारद्वाज चौहान चौधरी दास देवी दुबे गुप्ता गौतम जैन जायसवाल झा जोशी
कुमार कुमारी कुशवाहा लाल मालवीय मीणा मीना मिश्रा मौर्य नायक पांडे पाण्डेय पांडेय पटेल पाठक
प्रजापति प्रसाद राय राजपूत राठौर रावत साहू सक्सेना शर्मा शुक्ला सिंह सिन्हा सोनी श्रीवास्तव
तिवारी त्रिपाठी तोमर उपाध्याय वर्मा विश्वकर्मा यादव बाई बेगम खातून खान लोधी धाकड़ रजक
भील गोंड पासवान मांझी राम जाटव वाल्मीकि कोरी कोल साकेत निषाद केवट ठाकुर मेघवाल बैरवा
खटीक माली सैन नाई तेली कुम्हार लोहार सोनकर धोबी जाट गुर्जर अहीर सेंगर बुंदेला भदौरिया
कुशवाह दांगी मेहता पंडित दीक्षित
""".split())

# Words after a name that turn it into a place / institution / scheme.
PLACE_WORDS = set("""
road marg nagar hospital college school chowk stadium park colony bhawan bhavan vidyalaya mahavidyalaya
institute university foundation trust airport station street path setu yojana scheme award memorial
hall centre center ward market bazar bazaar sagar kendra mission abhiyan puram pur ganj bridge lane
avenue circle square garden club library museum medical clinic dispensary society sansthan samiti
""".split()) | set("मार्ग नगर अस्पताल विद्यालय महाविद्यालय योजना चौक भवन कॉलोनी स्टेडियम पुरस्कार मिशन अभियान केंद्र संस्थान समिति बाजार".split())
